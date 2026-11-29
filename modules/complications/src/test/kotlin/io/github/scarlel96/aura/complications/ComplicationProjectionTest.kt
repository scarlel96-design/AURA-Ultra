package io.github.scarlel96.aura.complications

import java.time.Instant

private fun t(seconds: Long) = Instant.ofEpochSecond(seconds)
private val window = ForecastWindow(t(20), t(80))
private val battery = ProjectionInput(FixtureScope.PUBLIC_SYNTHETIC, FixtureMetric.WATCH_BATTERY,
    FixtureKind.SYSTEM, FixtureStatus.VALID, 50, t(10), t(15), t(100), null)
private val rain = battery.copy(metric = FixtureMetric.RAIN_PROBABILITY, kind = FixtureKind.FORECAST, forecast = window)
private val types = setOf(SlotType.SHORT_TEXT, SlotType.RANGED_VALUE)
private fun project(input: ProjectionInput = battery, expected: FixtureMetric = input.metric, requested: SlotType = SlotType.SHORT_TEXT,
    supported: Set<SlotType> = types, language: DisplayLanguage = DisplayLanguage.EN, now: Instant = t(30)) =
    projectFixture(expected, requested, supported, language, input, now)
private fun clear(result: ProjectionResult, reason: ClearReason) = check(result == ProjectionResult.Clear(reason))
private fun candidate(result: ProjectionResult) = result as ProjectionResult.Candidate

fun main() {
    val tests = listOf<Pair<String, () -> Unit>>(
        "batteryTextAndRange" to { val c = candidate(project()); check(c.shortText == "50%" && c.rangedPercent == null && c.kind == FixtureKind.SYSTEM); val r = candidate(project(requested = SlotType.RANGED_VALUE)); check(r.rangedPercent == 50 && r.shortText == c.shortText) },
        "forecastDistinct" to { val c = candidate(project(rain)); check(c.shortText == "P50%" && c.kind == FixtureKind.FORECAST && c.description == "Rain forecast probability 50 percent") },
        "scopeBlocked" to { for (scope in listOf(FixtureScope.PROTECTED, FixtureScope.UNKNOWN)) clear(project(battery.copy(scope = scope)), ClearReason.SCOPE) },
        "metricAllowlist" to { for (m in listOf(FixtureMetric.HEALTH, FixtureMetric.PHONE_BATTERY, FixtureMetric.LOCATION)) clear(project(battery.copy(metric = m, kind = m.kind)), ClearReason.METRIC) },
        "metricMismatch" to { clear(project(rain, FixtureMetric.WATCH_BATTERY), ClearReason.METRIC) },
        "requestedTypeOnly" to { clear(project(requested = SlotType.UNSUPPORTED, supported = SlotType.values().toSet()), ClearReason.TYPE); clear(project(requested = SlotType.RANGED_VALUE, supported = setOf(SlotType.SHORT_TEXT)), ClearReason.TYPE); clear(project(supported = emptySet()), ClearReason.TYPE); check(candidate(project(supported = setOf(SlotType.SHORT_TEXT))).type == SlotType.SHORT_TEXT) },
        "statusClearsEvenWithPayload" to { val pairs = listOf(FixtureStatus.STALE to ClearReason.STALE, FixtureStatus.UNAVAILABLE to ClearReason.UNAVAILABLE, FixtureStatus.DENIED to ClearReason.DENIED, FixtureStatus.ERROR to ClearReason.ERROR); for ((s, r) in pairs) for (p in listOf(null, 0, 50)) clear(project(battery.copy(status = s, percent = p)), r) },
        "missingIsNotZero" to { clear(project(battery.copy(percent = null)), ClearReason.MISSING); check(candidate(project(battery.copy(percent = 0), requested = SlotType.RANGED_VALUE)).rangedPercent == 0) },
        "rangeNotClamped" to { for (p in listOf(Int.MIN_VALUE, -1, 101, Int.MAX_VALUE)) clear(project(battery.copy(percent = p)), ClearReason.RANGE) },
        "kindMismatch" to { for (i in listOf(battery, rain)) for (k in FixtureKind.values().filter { it != i.kind }) clear(project(i.copy(kind = k)), ClearReason.KIND) },
        "invalidChronology" to { clear(project(battery.copy(sourceAt = t(16))), ClearReason.TIME); clear(project(battery.copy(receivedAt = t(31))), ClearReason.TIME); for (e in listOf(t(14), t(15))) clear(project(battery.copy(expiresAt = e)), ClearReason.TIME) },
        "expiryBoundary" to { check(candidate(project(now = t(100).minusNanos(1))).validUntilExclusive == t(100)); clear(project(now = t(100)), ClearReason.STALE); clear(project(now = t(101)), ClearReason.STALE) },
        "forecastWindowRequired" to { clear(project(rain.copy(forecast = null)), ClearReason.FORECAST_WINDOW); clear(project(battery.copy(forecast = window)), ClearReason.FORECAST_WINDOW) },
        "forecastWindowBoundaries" to { clear(project(rain, now = t(20).minusNanos(1)), ClearReason.FORECAST_WINDOW); check(candidate(project(rain, now = t(20))).validFrom == t(20)); check(candidate(project(rain, now = t(80).minusNanos(1))).validUntilExclusive == t(80)); clear(project(rain, now = t(80)), ClearReason.FORECAST_WINDOW) },
        "invalidForecastMetadata" to { for (w in listOf(ForecastWindow(t(20), t(20)), ForecastWindow(t(21), t(20)))) clear(project(rain.copy(forecast = w)), ClearReason.FORECAST_WINDOW); clear(project(rain.copy(sourceAt = t(21), receivedAt = t(22))), ClearReason.FORECAST_WINDOW) },
        "expiryNeverExtended" to { for (e in listOf(t(50), t(80), t(90))) { val c = candidate(project(rain.copy(expiresAt = e))); check(c.validFrom == t(30) && c.validUntilExclusive == minOf(e, window.endExclusive)) } },
        "extremeInstantSafe" to { val c = candidate(project(battery.copy(sourceAt = Instant.MIN, receivedAt = Instant.MIN, expiresAt = Instant.MAX), now = Instant.MAX.minusNanos(1))); check(c.validUntilExclusive == Instant.MAX); clear(project(battery.copy(expiresAt = Instant.MAX), now = Instant.MAX), ClearReason.STALE) },
        "exhaustivePercentLanguageType" to { var count = 0; for (i in listOf(battery, rain)) for (p in 0..100) for (l in DisplayLanguage.values()) for (type in types) { val c = candidate(project(i.copy(percent = p), requested = type, language = l)); check(c.shortText == (if (i.kind == FixtureKind.FORECAST) "P$p%" else "$p%") && c.shortText.length <= 7); check(c.rangedPercent == if (type == SlotType.RANGED_VALUE) p else null); check(c.description.contains(p.toString()) && c.description.contains(if (l == DisplayLanguage.KO) "퍼센트" else "percent")); check(c.metric == i.metric && c.kind == i.kind && c.type == type && c.validFrom < c.validUntilExclusive); count++ }; check(count == 808) },
    )
    for ((name, test) in tests) { try { test(); println("PASS $name") } catch (e: Throwable) { throw IllegalStateException("FAIL $name", e) } }
    println("COMPLICATION_PROJECTION_RESULT ${tests.size} PASS / 0 FAIL; exhaustive projections 808")
}
