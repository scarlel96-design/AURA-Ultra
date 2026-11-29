package io.github.scarlel96.aura.health

import java.time.Instant

private val start = Instant.ofEpochSecond(100)
private val end = Instant.ofEpochSecond(200)
private val window = HealthWindow(start, end)
private fun input(f: HealthField, value: Double?, unit: HealthUnit = f.unit, period: HealthPeriod = f.period,
    from: Instant? = if (f.period == HealthPeriod.SAMPLE) null else start,
    to: Instant = if (f.period == HealthPeriod.SAMPLE) start else end) = DecodedHealthInput(f, unit, period, from, to, value)
private fun inspect(f: HealthField, value: Double?) = inspectHealthInput(f, window, input(f, value))
private fun rejected(r: HealthInputResult, why: HealthReject) = check(r == HealthInputResult.Rejected(why))
private fun candidate(r: HealthInputResult) = r as HealthInputResult.Candidate

fun main() {
    val tests = listOf<Pair<String, () -> Unit>>(
        "allFieldsPreserveIdentity" to { for (f in HealthField.values()) { val c = candidate(inspect(f, 10.0)); check(c.field == f && c.value == 10.0 && c.end == if (f.period == HealthPeriod.SAMPLE) start else end); check(c.start == if (f.period == HealthPeriod.SAMPLE) null else start) } },
        "missingDistinctFromZero" to { for (f in HealthField.values()) check(inspect(f, null) == HealthInputResult.Missing); check(candidate(inspect(HealthField.HC_DISTANCE, 0.0)).value == 0.0); rejected(inspect(HealthField.HC_HEART_RATE, 0.0), HealthReject.RANGE) },
        "providerFieldMismatch" to { rejected(inspectHealthInput(HealthField.HS_HEART_RATE, window, input(HealthField.HC_HEART_RATE, 80.0)), HealthReject.FIELD) },
        "activeTotalNotInterchangeable" to { rejected(inspectHealthInput(HealthField.HC_TOTAL_ENERGY, window, input(HealthField.HC_ACTIVE_ENERGY, 50.0)), HealthReject.FIELD) },
        "unitMismatch" to { for (f in HealthField.values()) for (u in HealthUnit.values()) if (u != f.unit) rejected(inspectHealthInput(f, window, input(f, 10.0, unit = u)), HealthReject.UNIT) },
        "periodMismatch" to { for (f in HealthField.values()) for (p in HealthPeriod.values()) if (p != f.period) rejected(inspectHealthInput(f, window, input(f, 10.0, period = p)), HealthReject.PERIOD) },
        "invalidWindow" to { val f = HealthField.HC_DISTANCE; for (w in listOf(HealthWindow(start, start), HealthWindow(end, start))) rejected(inspectHealthInput(f, w, input(f, 10.0)), HealthReject.WINDOW) },
        "sampleHalfOpenWindow" to { val f = HealthField.HC_HEART_RATE; check(candidate(inspectHealthInput(f, window, input(f, 80.0, to = start))).value == 80.0); check(candidate(inspectHealthInput(f, window, input(f, 80.0, to = end.minusNanos(1)))).value == 80.0); for (t in listOf(start.minusNanos(1), end, end.plusNanos(1))) rejected(inspectHealthInput(f, window, input(f, 80.0, to = t)), HealthReject.TIME) },
        "sampleRejectsIntervalStart" to { val f = HealthField.HS_HEART_RATE; rejected(inspectHealthInput(f, window, input(f, 80.0, from = start)), HealthReject.TIME) },
        "intervalExactBounds" to { for (f in HealthField.values().filter { it.period != HealthPeriod.SAMPLE }) { check(candidate(inspect(f, 10.0)).start == start); for (s in listOf(null, start.minusNanos(1), start.plusNanos(1), end)) rejected(inspectHealthInput(f, window, input(f, 10.0, from = s)), HealthReject.TIME); for (t in listOf(start, end.minusNanos(1), end.plusNanos(1))) rejected(inspectHealthInput(f, window, input(f, 10.0, to = t)), HealthReject.TIME) } },
        "missingDoesNotBypassMetadata" to { val f = HealthField.HC_DISTANCE; rejected(inspectHealthInput(f, window, input(f, null, unit = HealthUnit.PERCENT)), HealthReject.UNIT); rejected(inspectHealthInput(f, window, input(f, null, from = null)), HealthReject.TIME) },
        "nonFiniteRejected" to { for (f in HealthField.values()) for (v in listOf(Double.NaN, Double.POSITIVE_INFINITY, Double.NEGATIVE_INFINITY)) rejected(inspect(f, v), HealthReject.NON_FINITE) },
        "healthConnectHeartRateBounds" to { val f = HealthField.HC_HEART_RATE; for (v in listOf(1.0, 300.0, 80.0)) check(candidate(inspect(f, v)).value == v); for (v in listOf(-1.0, 0.0, 0.5, 1.5, 300.1, 301.0)) rejected(inspect(f, v), HealthReject.RANGE) },
        "healthServicesHeartRatePositive" to { val f = HealthField.HS_HEART_RATE; check(candidate(inspect(f, 80.5)).value == 80.5); for (v in listOf(-1.0, -0.0, 0.0)) rejected(inspect(f, v), HealthReject.RANGE) },
        "oxygenPercentageBounds" to { val f = HealthField.HC_OXYGEN_SATURATION; for (v in listOf(0.0, 95.5, 100.0)) check(candidate(inspect(f, v)).value == v); for (v in listOf(-0.1, 100.1)) rejected(inspect(f, v), HealthReject.RANGE) },
        "negativeTotalsRejected" to { for (f in HealthField.values().filter { it.period != HealthPeriod.SAMPLE }) { rejected(inspect(f, -0.01), HealthReject.RANGE); check(candidate(inspect(f, -0.0)).value.toRawBits() == 0L) } },
        "extremeInstantBoundsNoArithmetic" to { val f = HealthField.HC_DISTANCE; val w = HealthWindow(Instant.MIN, Instant.MAX); val c = candidate(inspectHealthInput(f, w, input(f, 10.0, from = Instant.MIN, to = Instant.MAX))); check(c.start == Instant.MIN && c.end == Instant.MAX) },
    )
    for ((name, test) in tests) { try { test(); println("PASS $name") } catch (e: Throwable) { throw IllegalStateException("FAIL $name", e) } }
    println("HEALTH_INPUT_RESULT ${tests.size} PASS / 0 FAIL")
}
