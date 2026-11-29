package io.github.scarlel96.aura.sensors

enum class ChargeState { UNKNOWN, CHARGING, DISCHARGING, NOT_CHARGING, FULL }
data class DecodedBattery(val level: Int?, val scale: Int?, val status: ChargeState, val plugged: Boolean?)
sealed interface BatteryResult {
    data object Missing : BatteryResult
    data object Invalid : BatteryResult
    class Candidate internal constructor(val percent: Double, val status: ChargeState, val plugged: Boolean?) : BatteryResult
}

/** Keep charge status distinct from external power. Do not guess missing values. */
fun inspectBattery(raw: DecodedBattery): BatteryResult {
    val level = raw.level
    val scale = raw.scale
    if (level == null && scale == null) return BatteryResult.Missing
    if (level == null || scale == null || scale <= 0 || level < 0 || level > scale) return BatteryResult.Invalid
    return BatteryResult.Candidate(level.toDouble() * 100.0 / scale, raw.status, raw.plugged)
}

private fun validToken(value: String): Boolean = value.length in 1..128 && value.all { it in 'a'..'z' || it in 'A'..'Z' || it in '0'..'9' || it == '-' || it == '_' }

enum class PhoneLink { CONNECTED, DISCONNECTED, UNKNOWN, ERROR }
data class PhoneRequest(val peer: String, val session: String, val request: String, val startedMs: Long)
data class PhoneReply(val peer: String, val session: String, val request: String, val receivedMs: Long, val battery: DecodedBattery)
enum class PhoneReject { LINK, MISSING, TOKEN, CORRELATION, CLOCK, TIMEOUT, STALE, BATTERY }
sealed interface PhoneBatteryResult {
    data class NoValue(val link: PhoneLink, val reason: PhoneReject) : PhoneBatteryResult
    class Candidate internal constructor(val battery: BatteryResult.Candidate, val requestStartedMs: Long, val receivedMs: Long) : PhoneBatteryResult
}

/** Inspect a decoded reply. The adapter owns peer authentication and request consumption.
 * Stamp receivedMs on the receiver. Use one receiver boot and monotonic clock.
 * The adapter must request a new measurement, not relabel a stored DataItem.
 */
fun inspectPhoneReply(expected: PhoneRequest, link: PhoneLink, reply: PhoneReply?, nowMs: Long): PhoneBatteryResult {
    fun no(reason: PhoneReject) = PhoneBatteryResult.NoValue(link, reason)
    if (link != PhoneLink.CONNECTED) return no(PhoneReject.LINK)
    if (!validToken(expected.peer) || !validToken(expected.session) || !validToken(expected.request)) return no(PhoneReject.TOKEN)
    if (expected.startedMs < 0 || nowMs < expected.startedMs) return no(PhoneReject.CLOCK)
    if (reply == null) return no(if (nowMs - expected.startedMs >= 30_000L) PhoneReject.TIMEOUT else PhoneReject.MISSING)
    if (reply.peer != expected.peer || reply.session != expected.session || reply.request != expected.request) return no(PhoneReject.CORRELATION)
    if (reply.receivedMs < expected.startedMs || nowMs < reply.receivedMs) return no(PhoneReject.CLOCK)
    if (reply.receivedMs - expected.startedMs >= 30_000L) return no(PhoneReject.TIMEOUT)
    if (nowMs - expected.startedMs >= 300_000L) return no(PhoneReject.STALE)
    return when (val battery = inspectBattery(reply.battery)) {
        is BatteryResult.Candidate -> PhoneBatteryResult.Candidate(battery, expected.startedMs, reply.receivedMs)
        BatteryResult.Missing -> no(PhoneReject.MISSING)
        BatteryResult.Invalid -> no(PhoneReject.BATTERY)
    }
}

data class DischargeSample(val boot: String, val regime: String, val elapsedMs: Long, val percent: Int,
    val status: ChargeState, val plugged: Boolean?)
enum class EstimateReject { COUNT, IDENTITY, TIME, STALE, CHARGE, RANGE, RISING, GAP, SPAN, DROP, HORIZON }
sealed interface DischargeResult {
    data class NoEstimate(val reason: EstimateReject) : DischargeResult
    /** Linear extrapolation only. Not a measured remaining time or confidence interval. */
    class LinearEstimate internal constructor(val minutes: Long, val asOfMs: Long, val sampleSpanMs: Long, val dropPoints: Int) : DischargeResult
}

/** Inspect stable samples from one local boot and comparable usage regime. */
fun estimateDischarge(samples: List<DischargeSample>, nowMs: Long): DischargeResult {
    fun no(reason: EstimateReject) = DischargeResult.NoEstimate(reason)
    if (samples.size !in 3..128) return no(EstimateReject.COUNT)
    val first = samples.first()
    val last = samples.last()
    if (!validToken(first.boot) || !validToken(first.regime)) return no(EstimateReject.IDENTITY)
    var previous: DischargeSample? = null
    for (sample in samples) {
        if (sample.boot != first.boot || sample.regime != first.regime) return no(EstimateReject.IDENTITY)
        if (sample.elapsedMs < 0 || sample.elapsedMs > nowMs) return no(EstimateReject.TIME)
        if (sample.status != ChargeState.DISCHARGING || sample.plugged != false) return no(EstimateReject.CHARGE)
        if (sample.percent !in 0..100) return no(EstimateReject.RANGE)
        if (previous != null) {
            if (sample.elapsedMs <= previous.elapsedMs) return no(EstimateReject.TIME)
            if (sample.elapsedMs - previous.elapsedMs > 7_200_000L) return no(EstimateReject.GAP)
            if (sample.percent > previous.percent) return no(EstimateReject.RISING)
        }
        previous = sample
    }
    if (nowMs - last.elapsedMs >= 300_000L) return no(EstimateReject.STALE)
    val span = last.elapsedMs - first.elapsedMs
    if (span !in 1_800_000L..21_600_000L) return no(EstimateReject.SPAN)
    val drop = first.percent - last.percent
    if (drop < 3) return no(EstimateReject.DROP)
    val numerator = last.percent.toLong() * span
    if (numerator > 259_200_000L * drop) return no(EstimateReject.HORIZON)
    return DischargeResult.LinearEstimate(numerator / (drop * 60_000L), last.elapsedMs, span, drop)
}
