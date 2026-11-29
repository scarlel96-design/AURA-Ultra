package io.github.scarlel96.aura.weather

import java.time.Instant
import java.util.Collections

/** Decoded rows only. The transport must validate the response envelope and bound bytes. */
data class KmaRow(val time: KmaRowTime, val category: String, val value: String?)
data class KmaPage(val resultCode: String, val pageNo: Int, val numOfRows: Int, val totalCount: Int,
                   val receivedAt: Instant, val rows: List<KmaRow>)
data class KmaBatchRequest(val nx: Int, val ny: Int, val issuedAt: Instant,
                           val start: Instant, val endExclusive: Instant, val pageSize: Int,
                           val maxRows: Int, val maxPages: Int, val maxValueChars: Int)

enum class KmaBatchError { REQUEST, PROVIDER_RESULT, PAGE, COUNT, TIME, DUPLICATE, FIELD, VALUE }
sealed interface KmaCandidateValue {
    data class Numeric(val quantity: QuantityResult.Value) : KmaCandidateValue
    data object UnverifiedSpecial : KmaCandidateValue
    data object UnsupportedField : KmaCandidateValue
}
data class KmaCandidate(val category: String, val validAt: Instant, val value: KmaCandidateValue)
sealed interface KmaBatchResult {
    data class Complete(val issuedAt: Instant, val lastReceipt: Instant, val rows: List<KmaCandidate>) : KmaBatchResult
    data object Empty : KmaBatchResult
    data class Rejected(val reason: KmaBatchError) : KmaBatchResult
}

private val decimal = Regex("-?[0-9]+(?:\\.[0-9]+)?")

/** Provisional scalar subset from the historical guide. Do not use as a publication contract. */
private fun candidateValue(category: String, raw: String): KmaCandidateValue? {
    val pair = when (category) {
        "TMP" -> WeatherMetric.TEMPERATURE to WeatherUnit.CELSIUS
        "REH" -> WeatherMetric.RELATIVE_HUMIDITY to WeatherUnit.PERCENT
        "POP" -> WeatherMetric.PRECIPITATION_PROBABILITY to WeatherUnit.PERCENT
        else -> return KmaCandidateValue.UnsupportedField
    }
    if (!decimal.matches(raw)) return null
    val number = raw.toDoubleOrNull() ?: return null
    if (!number.isFinite() || (number == 0.0 && raw.any { it in '1'..'9' })) return null
    // Do not promote historical missing markers to readings or assume current semantics.
    if (number >= 900 || number <= -900) return KmaCandidateValue.UnverifiedSpecial
    val normalized = normalizeWeatherQuantity(pair.first, pair.second, number)
    return (normalized as? QuantityResult.Value)?.let { KmaCandidateValue.Numeric(it) }
}

/**
 * Validate a complete, ordered batch for one request. Do not return partial pages.
 * Require stable input lists and a confirmed KST endpoint contract.
 * Treat receipt timestamps as caller metadata. Do not infer actual acquisition or authority.
 * Complete means structural completeness, not field coverage, freshness or publication approval.
 */
fun assembleKmaPages(request: KmaBatchRequest, pages: List<KmaPage>): KmaBatchResult {
    fun reject(reason: KmaBatchError) = KmaBatchResult.Rejected(reason)
    if (request.pageSize <= 0 || request.maxRows <= 0 || request.maxPages <= 0 || request.maxValueChars <= 0 ||
        request.nx <= 0 || request.ny <= 0 || request.start < request.issuedAt || request.start >= request.endExclusive) return reject(KmaBatchError.REQUEST)
    if (pages.isEmpty() || pages.size > request.maxPages) return reject(KmaBatchError.PAGE)
    if (pages.any { it.resultCode != "00" }) return reject(KmaBatchError.PROVIDER_RESULT)
    val total = pages.first().totalCount
    if (total < 0 || total > request.maxRows) return reject(KmaBatchError.COUNT)
    val expectedPages = if (total == 0) 1 else (total - 1) / request.pageSize + 1
    if (pages.size != expectedPages) return reject(KmaBatchError.PAGE)
    val result = ArrayList<KmaCandidate>()
    val seen = HashSet<Pair<Instant, String>>()
    var remaining = total
    var lastReceipt = request.issuedAt
    for ((index, page) in pages.withIndex()) {
        if (page.pageNo != index + 1 || page.numOfRows != request.pageSize) return reject(KmaBatchError.PAGE)
        if (page.totalCount != total || page.rows.size != minOf(remaining, request.pageSize)) return reject(KmaBatchError.COUNT)
        if (page.receivedAt < lastReceipt) return reject(KmaBatchError.TIME)
        lastReceipt = page.receivedAt
        for (row in page.rows) {
            val time = validateKmaRowTime(row.time, request.nx, request.ny, request.issuedAt, page.receivedAt)
                ?: return reject(KmaBatchError.TIME)
            if (time.validAt < request.start || time.validAt >= request.endExclusive) return reject(KmaBatchError.TIME)
            if (row.category.length != 3 || row.category.any { it !in 'A'..'Z' }) return reject(KmaBatchError.FIELD)
            if (!seen.add(time.validAt to row.category)) return reject(KmaBatchError.DUPLICATE)
            val raw = row.value ?: return reject(KmaBatchError.VALUE)
            if (raw.isBlank() || raw.length > request.maxValueChars || raw.any { it.isISOControl() }) return reject(KmaBatchError.VALUE)
            val value = candidateValue(row.category, raw) ?: return reject(KmaBatchError.VALUE)
            result.add(KmaCandidate(row.category, time.validAt, value))
        }
        remaining -= page.rows.size
    }
    if (remaining != 0) return reject(KmaBatchError.COUNT)
    if (total == 0) return KmaBatchResult.Empty
    return KmaBatchResult.Complete(request.issuedAt, lastReceipt, Collections.unmodifiableList(result))
}
