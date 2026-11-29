package io.github.scarlel96.aura.health

import java.time.Instant

enum class HealthUnit { BPM, METERS, KILOCALORIES, PERCENT }
enum class HealthPeriod { SAMPLE, INTERVAL, EXERCISE_TOTAL }
enum class HealthField(val unit: HealthUnit, val period: HealthPeriod) {
    HS_HEART_RATE(HealthUnit.BPM, HealthPeriod.SAMPLE),
    HS_DISTANCE_TOTAL(HealthUnit.METERS, HealthPeriod.EXERCISE_TOTAL),
    HS_CALORIES_TOTAL(HealthUnit.KILOCALORIES, HealthPeriod.EXERCISE_TOTAL),
    HC_HEART_RATE(HealthUnit.BPM, HealthPeriod.SAMPLE),
    HC_OXYGEN_SATURATION(HealthUnit.PERCENT, HealthPeriod.SAMPLE),
    HC_DISTANCE(HealthUnit.METERS, HealthPeriod.INTERVAL),
    HC_ACTIVE_ENERGY(HealthUnit.KILOCALORIES, HealthPeriod.INTERVAL),
    HC_TOTAL_ENERGY(HealthUnit.KILOCALORIES, HealthPeriod.INTERVAL),
}

class HealthWindow(val start: Instant, val endExclusive: Instant)
class DecodedHealthInput(val field: HealthField, val unit: HealthUnit, val period: HealthPeriod,
    val start: Instant?, val end: Instant, val value: Double?)

enum class HealthReject { FIELD, UNIT, PERIOD, WINDOW, TIME, NON_FINITE, RANGE }
sealed interface HealthInputResult {
    data class Rejected(val reason: HealthReject) : HealthInputResult
    data object Missing : HealthInputResult
    class Candidate internal constructor(val field: HealthField, val start: Instant?,
        val end: Instant, val value: Double) : HealthInputResult
}

/**
 * Inspect decoded synthetic input only. This result does not grant access or publication.
 * The adapter supplies exact field identity and canonical SDK units.
 * Match sample times to a half-open window. Match interval bounds exactly.
 * Do not infer authority, freshness, history permission, or medical meaning.
 */
fun inspectHealthInput(expected: HealthField, window: HealthWindow, input: DecodedHealthInput): HealthInputResult {
    fun reject(reason: HealthReject) = HealthInputResult.Rejected(reason)
    if (window.start >= window.endExclusive) return reject(HealthReject.WINDOW)
    if (input.field != expected) return reject(HealthReject.FIELD)
    if (input.unit != expected.unit) return reject(HealthReject.UNIT)
    if (input.period != expected.period) return reject(HealthReject.PERIOD)
    if (expected.period == HealthPeriod.SAMPLE) {
        if (input.start != null || input.end < window.start || input.end >= window.endExclusive) return reject(HealthReject.TIME)
    } else if (input.start != window.start || input.end != window.endExclusive) {
        return reject(HealthReject.TIME)
    }
    val value = input.value ?: return HealthInputResult.Missing
    if (!value.isFinite()) return reject(HealthReject.NON_FINITE)
    val valid = when (expected) {
        HealthField.HS_HEART_RATE -> value > 0.0
        HealthField.HC_HEART_RATE -> value in 1.0..300.0 && value % 1.0 == 0.0
        HealthField.HC_OXYGEN_SATURATION -> value in 0.0..100.0
        else -> value >= 0.0
    }
    if (!valid) return reject(HealthReject.RANGE)
    return HealthInputResult.Candidate(expected, input.start, input.end, if (value == 0.0) 0.0 else value)
}
