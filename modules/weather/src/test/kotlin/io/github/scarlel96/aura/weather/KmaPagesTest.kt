package io.github.scarlel96.aura.weather

import java.time.Instant

private val issue = Instant.parse("2025-12-31T23:00:00Z")
private val received = issue.plusSeconds(600)
private val req = KmaBatchRequest(1, 2, issue, issue, issue.plusSeconds(10800), 2, 8, 4, 32)
private fun row(cat: String, value: String? = "0", time: String = "0900") = KmaRow(KmaRowTime("20260101", "0800", "20260101", time, 1, 2), cat, value)
private fun page(n: Int, total: Int, vararg rows: KmaRow) = KmaPage("00", n, 2, total, received, rows.toList())
private fun assemble(vararg pages: KmaPage, request: KmaBatchRequest = req) = assembleKmaPages(request, pages.toList())
private fun reject(reason: KmaBatchError) = KmaBatchResult.Rejected(reason)
private fun values(vararg rows: KmaRow) = (assemble(page(1, rows.size, *rows)) as KmaBatchResult.Complete).rows.map { it.value }
private fun num(metric: WeatherMetric, unit: WeatherUnit, value: Double) = KmaCandidateValue.Numeric(QuantityResult.Value(metric, unit, value))

fun main() {
    val tests: List<Pair<String, () -> Unit>> = listOf(
        "completePagesPreserveIdentity" to {
            val second = page(2, 3, row("POP", "100")).copy(receivedAt = received.plusSeconds(1))
            val result = assemble(page(1, 3, row("TMP", "-2.5"), row("REH", "0")), second) as KmaBatchResult.Complete
            check(result.issuedAt == issue && result.lastReceipt == second.receivedAt && result.rows.size == 3)
            check(result.rows.map { it.value } == listOf(num(WeatherMetric.TEMPERATURE, WeatherUnit.CELSIUS, -2.5), num(WeatherMetric.RELATIVE_HUMIDITY, WeatherUnit.PERCENT, 0.0), num(WeatherMetric.PRECIPITATION_PROBABILITY, WeatherUnit.PERCENT, 100.0)))
        },
        "emptyIsNotZero" to { check(assemble(page(1, 0)) == KmaBatchResult.Empty); check(assemble() == reject(KmaBatchError.PAGE)) },
        "providerErrorRejectsEntireBatch" to { check(assemble(page(1, 3, row("TMP"), row("REH")), page(2, 3, row("POP")).copy(resultCode = "03")) == reject(KmaBatchError.PROVIDER_RESULT)) },
        "missingOrExtraPageRejected" to { check(assemble(page(1, 3, row("TMP"), row("REH"))) == reject(KmaBatchError.PAGE)); check(assemble(page(1, 1, row("TMP")), page(2, 1)) == reject(KmaBatchError.PAGE)) },
        "wrongPageIndexOrSize" to { check(assemble(page(2, 1, row("TMP"))) == reject(KmaBatchError.PAGE)); check(assemble(page(1, 1, row("TMP")).copy(numOfRows = 3)) == reject(KmaBatchError.PAGE)) },
        "countsAndLimits" to { check(assemble(page(1, -1)) == reject(KmaBatchError.COUNT)); check(assemble(page(1, 9)) == reject(KmaBatchError.COUNT)); check(assemble(page(1, 2, row("TMP"))) == reject(KmaBatchError.COUNT)); check(assemble(page(1, 1, row("TMP"), row("REH"))) == reject(KmaBatchError.COUNT)); check(assemble(page(1, 3, row("TMP"), row("REH")), page(2, 4, row("POP"))) == reject(KmaBatchError.COUNT)) },
        "duplicateAcrossPagesRejected" to { check(assemble(page(1, 3, row("TMP"), row("REH")), page(2, 3, row("TMP", "1"))) == reject(KmaBatchError.DUPLICATE)) },
        "sameFieldDifferentTimeAllowed" to { check(values(row("TMP"), row("TMP", "1", "1000")).size == 2) },
        "wrongGridIssueAndHorizon" to { val r = row("TMP"); for (bad in listOf(r.copy(time = r.time.copy(nx = 3)), r.copy(time = r.time.copy(baseTime = "0500")), row("TMP", "0", "1100"), row("TMP", "0", "0700"))) check(assemble(page(1, 1, bad)) == reject(KmaBatchError.TIME)) },
        "receiptOrderAndFutureIssue" to { check(assemble(page(1, 0).copy(receivedAt = issue.minusSeconds(1))) == reject(KmaBatchError.TIME)); check(assemble(page(1, 3, row("TMP"), row("REH")), page(2, 3, row("POP")).copy(receivedAt = received.minusSeconds(1))) == reject(KmaBatchError.TIME)) },
        "specialValuesNotReadings" to { for (v in listOf("900", "-900", "999", "-999.0")) for (f in listOf("TMP", "POP", "REH")) check(values(row(f, v)).single() == KmaCandidateValue.UnverifiedSpecial) },
        "categoriesNeverInventQuantity" to { for (c in listOf("PCP", "SNO", "WSD", "SKY", "PTY", "ABC")) check(values(row(c, "1")).single() == KmaCandidateValue.UnsupportedField); check(values(row("PCP", "강수없음")).single() == KmaCandidateValue.UnsupportedField) },
        "malformedAndRangeRejected" to { for (v in listOf(null, "", "NaN", "Infinity", "1e2", " 1", "１", "0x1", "1\n", "-274")) check(assemble(page(1, 1, row("TMP", v))) == reject(KmaBatchError.VALUE)); for (f in listOf("REH", "POP")) for (v in listOf("101", "-1")) check(assemble(page(1, 1, row(f, v))) == reject(KmaBatchError.VALUE)) },
        "underflowCannotBecomeZero" to { check(assemble(page(1, 1, row("TMP", "0." + "0".repeat(350) + "1")), request = req.copy(maxValueChars = 400)) == reject(KmaBatchError.VALUE)); check(assemble(page(1, 1, row("PCP", "  "))) == reject(KmaBatchError.VALUE)) },
        "boundedAndInvalidRequest" to { check(assemble(page(1, 1, row("TMP", "0".repeat(33)))) == reject(KmaBatchError.VALUE)); check(assemble(page(1, 1, row("TMP")), request = req.copy(pageSize = 0)) == reject(KmaBatchError.REQUEST)); check(assemble(page(1, 3, row("TMP"), row("REH")), page(2, 3, row("POP")), request = req.copy(maxPages = 1)) == reject(KmaBatchError.PAGE)) },
        "invalidCategoryAndLateInvalidRow" to { check(assemble(page(1, 1, row("tmp"))) == reject(KmaBatchError.FIELD)); check(assemble(page(1, 3, row("TMP"), row("REH")), page(2, 3, row("POP", "101"))) == reject(KmaBatchError.VALUE)) },
        "outputDoesNotRetainInputList" to { val rows = mutableListOf(row("TMP")); val result = assemble(page(1, 1).copy(rows = rows)) as KmaBatchResult.Complete; rows.clear(); check(result.rows.size == 1); try { (result.rows as MutableList).clear(); error("mutable output") } catch (_: UnsupportedOperationException) {} },
        "completePaginationMatrix" to {
            for (size in 1..8) for (total in 0..32) {
                val rows = (0 until total).map { row("ABC", "0", "%02d00".format(9 + it % 12)).copy(category = "A" + ('A' + it / 12) + ('A' + it % 12)) }
                val pages = if (total == 0) listOf(emptyList()) else rows.chunked(size)
                val result = assembleKmaPages(req.copy(pageSize = size, maxRows = 32, maxPages = 32, endExclusive = issue.plusSeconds(86400)), pages.mapIndexed { i, p -> KmaPage("00", i+1, size, total, received, p) })
                check(if (total == 0) result == KmaBatchResult.Empty else result is KmaBatchResult.Complete && result.rows.size == total)
            }
        },
    )
    check(tests.size == 18 && tests.map { it.first }.toSet().size == 18)
    for ((name, test) in tests) { test(); println("PASS $name") }
    println("KMA_PAGE_RESULT 18 PASS / 0 FAIL; paginationCases=264")
}
