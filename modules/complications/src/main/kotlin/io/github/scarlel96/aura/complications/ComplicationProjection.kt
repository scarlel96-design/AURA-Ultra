package io.github.scarlel96.aura.complications

import java.time.Instant

enum class FixtureScope { PUBLIC_SYNTHETIC, PROTECTED, UNKNOWN }
enum class FixtureKind { SYSTEM, FORECAST, OBSERVED, ESTIMATED }
enum class FixtureMetric(val kind: FixtureKind) {
    WATCH_BATTERY(FixtureKind.SYSTEM), RAIN_PROBABILITY(FixtureKind.FORECAST),
    HEALTH(FixtureKind.OBSERVED), PHONE_BATTERY(FixtureKind.SYSTEM), LOCATION(FixtureKind.OBSERVED)
}
enum class FixtureStatus { VALID, STALE, UNAVAILABLE, DENIED, ERROR }
enum class SlotType { SHORT_TEXT, RANGED_VALUE, UNSUPPORTED }
enum class DisplayLanguage { EN, KO }
data class ForecastWindow(val start: Instant, val endExclusive: Instant)
data class ProjectionInput(val scope: FixtureScope, val metric: FixtureMetric, val kind: FixtureKind,
    val status: FixtureStatus, val percent: Int?, val sourceAt: Instant, val receivedAt: Instant,
    val expiresAt: Instant, val forecast: ForecastWindow?)
enum class ClearReason { SCOPE, METRIC, TYPE, STALE, UNAVAILABLE, DENIED, ERROR, MISSING, RANGE, KIND, TIME, FORECAST_WINDOW }
sealed interface ProjectionResult {
    data class Clear(val reason: ClearReason) : ProjectionResult
    class Candidate internal constructor(val metric: FixtureMetric, val kind: FixtureKind, val type: SlotType,
        val shortText: String, val description: String, val rangedPercent: Int?,
        val validFrom: Instant, val validUntilExclusive: Instant) : ProjectionResult
}

/** Project synthetic fixtures only. Never publish this result directly to a device.
 * Scope labels are not authorization. Keep the validity interval half-open.
 * A clear result requests explicit no-data, not retention of a previous value.
 */
fun projectFixture(expected: FixtureMetric, requested: SlotType, supported: Set<SlotType>,
    language: DisplayLanguage, input: ProjectionInput, now: Instant): ProjectionResult {
    fun clear(reason: ClearReason) = ProjectionResult.Clear(reason)
    if (input.scope != FixtureScope.PUBLIC_SYNTHETIC) return clear(ClearReason.SCOPE)
    if (expected != FixtureMetric.WATCH_BATTERY && expected != FixtureMetric.RAIN_PROBABILITY) return clear(ClearReason.METRIC)
    if (input.metric != expected) return clear(ClearReason.METRIC)
    if (requested == SlotType.UNSUPPORTED || requested !in supported) return clear(ClearReason.TYPE)
    when (input.status) {
        FixtureStatus.STALE -> return clear(ClearReason.STALE)
        FixtureStatus.UNAVAILABLE -> return clear(ClearReason.UNAVAILABLE)
        FixtureStatus.DENIED -> return clear(ClearReason.DENIED)
        FixtureStatus.ERROR -> return clear(ClearReason.ERROR)
        FixtureStatus.VALID -> Unit
    }
    if (input.kind != expected.kind) return clear(ClearReason.KIND)
    if (input.sourceAt > input.receivedAt || input.receivedAt > now || input.expiresAt <= input.receivedAt) return clear(ClearReason.TIME)
    if (now >= input.expiresAt) return clear(ClearReason.STALE)
    var end = input.expiresAt
    if (expected.kind == FixtureKind.FORECAST) {
        val window = input.forecast ?: return clear(ClearReason.FORECAST_WINDOW)
        if (window.start >= window.endExclusive || input.sourceAt > window.start || now < window.start || now >= window.endExclusive) return clear(ClearReason.FORECAST_WINDOW)
        end = minOf(end, window.endExclusive)
    } else if (input.forecast != null) return clear(ClearReason.FORECAST_WINDOW)
    val percent = input.percent ?: return clear(ClearReason.MISSING)
    if (percent !in 0..100) return clear(ClearReason.RANGE)
    val forecast = expected == FixtureMetric.RAIN_PROBABILITY
    val text = if (forecast) "P$percent%" else "$percent%"
    val description = when (language) {
        DisplayLanguage.EN -> if (forecast) "Rain forecast probability $percent percent" else "Watch battery $percent percent"
        DisplayLanguage.KO -> if (forecast) "강수 예보 확률 $percent 퍼센트" else "워치 배터리 $percent 퍼센트"
    }
    return ProjectionResult.Candidate(expected, input.kind, requested, text, description,
        if (requested == SlotType.RANGED_VALUE) percent else null, now, end)
}
