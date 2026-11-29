package io.github.scarlel96.aura.health

import java.time.Duration
import java.time.Instant
import kotlin.random.Random

private fun t(seconds: Long) = Instant.ofEpochSecond(seconds)
private fun d(seconds: Long) = Duration.ofSeconds(seconds)
private val w = HealthWindow(t(0), t(100))
private fun stage(a: Long, b: Long, code: Int) = DecodedSleepStage(t(a), t(b), code)
private fun session(vararg stages: DecodedSleepStage) = DecodedSleepSession(t(10), t(90), stages.toList())
private fun inspect(s: DecodedSleepSession? = session(), state: SleepReadState = SleepReadState.COMPLETE,
    window: HealthWindow = w, now: Instant = t(100)) = inspectSleepHistory(window, now, state, s)
private fun candidate(r: SleepHistoryResult) = r as SleepHistoryResult.Candidate
private fun reject(r: SleepHistoryResult, reason: SleepReject) = check(r == SleepHistoryResult.Rejected(reason))

fun main() {
    val tests = listOf<Pair<String, () -> Unit>>(
        "allStageCodes" to {
            for (code in 0..7) {
                val c = candidate(inspect(session(stage(10, 90, code))))
                check(c.sessionDuration == d(80) && c.unrecordedDuration.isZero)
                when (code) {
                    0 -> check(c.unknownStageDuration == d(80) && c.asleepDuration == null && c.awakeDuration == null)
                    1, 3, 7 -> check(c.asleepDuration == Duration.ZERO && c.awakeDuration == d(80))
                    else -> check(c.asleepDuration == d(80) && c.awakeDuration == Duration.ZERO)
                }
            }
        },
        "mixedStagesAndSessionDuration" to {
            val c = candidate(inspect(session(stage(10, 20, 1), stage(20, 60, 2), stage(60, 90, 5))))
            check(c.sessionDuration == d(80) && c.asleepDuration == d(70) && c.awakeDuration == d(10))
        },
        "missingStagesNotZero" to {
            val c = candidate(inspect())
            check(c.asleepDuration == null && c.awakeDuration == null && c.unrecordedDuration == d(80) && c.unknownStageDuration.isZero)
        },
        "unknownDistinctFromGap" to {
            val c = candidate(inspect(session(stage(20, 30, 0), stage(40, 90, 6))))
            check(c.unknownStageDuration == d(10) && c.unrecordedDuration == d(20) && c.asleepDuration == null && c.awakeDuration == null)
        },
        "unknownOnlyNeverClassified" to {
            val c = candidate(inspect(session(stage(10, 90, 0))))
            check(c.asleepDuration == null && c.awakeDuration == null)
        },
        "sortAndTouchingIntervals" to {
            val c = candidate(inspect(session(stage(40, 90, 4), stage(10, 40, 7))))
            check(c.asleepDuration == d(50) && c.awakeDuration == d(30))
        },
        "overlapRejected" to { reject(inspect(session(stage(10, 50, 2), stage(49, 90, 1))), SleepReject.OVERLAP) },
        "duplicateRejected" to { val x = stage(10, 90, 2); reject(inspect(session(x, x)), SleepReject.OVERLAP) },
        "stageBoundsRejected" to {
            for (x in listOf(stage(9, 20, 2), stage(20, 91, 2), stage(30, 30, 2), stage(50, 40, 2))) {
                reject(inspect(session(x)), SleepReject.STAGE_TIME)
            }
        },
        "unknownFutureCodeRejected" to { for (code in listOf(-1, 8, Int.MAX_VALUE)) reject(inspect(session(stage(10, 90, code))), SleepReject.STAGE_CODE) },
        "windowBoundsRejected" to {
            for (window in listOf(HealthWindow(t(0), t(0)), HealthWindow(t(10), t(0)))) reject(inspect(window = window), SleepReject.WINDOW)
            for (s in listOf(DecodedSleepSession(t(-1), t(90), emptyList()), DecodedSleepSession(t(10), t(101), emptyList()), DecodedSleepSession(t(90), t(90), emptyList()), DecodedSleepSession(t(90), t(10), emptyList()))) reject(inspect(s), SleepReject.SESSION_TIME)
        },
        "exactWindowAndReferenceEquality" to { val c = candidate(inspect(DecodedSleepSession(t(0), t(100), emptyList()))); check(c.start == t(0) && c.end == t(100)) },
        "futureSessionRejected" to { reject(inspect(now = t(90).minusNanos(1)), SleepReject.FUTURE_SESSION) },
        "noValueStatesDistinct" to {
            for (state in SleepReadState.values().filter { it != SleepReadState.COMPLETE }) {
                check(inspect(null, state) == SleepHistoryResult.NoValue(state))
                reject(inspect(session(), state), SleepReject.STATE_PAYLOAD)
            }
            reject(inspect(null), SleepReject.STATE_PAYLOAD)
        },
        "stageLimit" to {
            val start = t(10)
            val xs = List(4096) { i -> DecodedSleepStage(start.plusNanos(i.toLong()), start.plusNanos(i.toLong() + 1), 2) }
            check(candidate(inspect(DecodedSleepSession(start, t(90), xs))).asleepDuration == null)
            reject(inspect(DecodedSleepSession(start, t(90), xs + xs.last())), SleepReject.STAGE_LIMIT)
        },
        "nanosecondPrecision" to {
            val c = candidate(inspect(DecodedSleepSession(t(10), t(10).plusNanos(2), listOf(DecodedSleepStage(t(10), t(10).plusNanos(1), 2), DecodedSleepStage(t(10).plusNanos(1), t(10).plusNanos(2), 1)))))
            check(c.asleepDuration == Duration.ofNanos(1) && c.awakeDuration == Duration.ofNanos(1))
        },
        "immutableSummary" to {
            val xs = mutableListOf(stage(10, 90, 2)); val c = candidate(inspect(DecodedSleepSession(t(10), t(90), xs)))
            xs.clear(); check(c.asleepDuration == d(80) && c.unrecordedDuration.isZero)
        },
        "randomPartitionOracle" to {
            val rng = Random(20261129)
            repeat(10000) {
                val slots = IntArray(80) { rng.nextInt(-1, 8) }
                val xs = slots.asList().mapIndexedNotNull { i, code -> if (code < 0) null else stage(10L + i, 11L + i, code) }.shuffled(rng)
                val c = candidate(inspect(DecodedSleepSession(t(10), t(90), xs)))
                val gap = slots.count { it < 0 }; val unknown = slots.count { it == 0 }
                check(c.unrecordedDuration == d(gap.toLong()) && c.unknownStageDuration == d(unknown.toLong()))
                if (gap + unknown == 0) {
                    val asleep = slots.count { it in listOf(2, 4, 5, 6) }
                    check(c.asleepDuration == d(asleep.toLong()) && c.awakeDuration == d(80L - asleep))
                } else check(c.asleepDuration == null && c.awakeDuration == null)
            }
            repeat(1000) {
                val split = rng.nextInt(1, 80)
                val a = rng.nextInt(1, 8); val b = rng.nextInt(1, 8)
                val c = candidate(inspect(session(stage(10, 10L + split, a), stage(10L + split, 90, b))))
                val expected = (if (a in listOf(2, 4, 5, 6)) split else 0) + (if (b in listOf(2, 4, 5, 6)) 80 - split else 0)
                check(c.asleepDuration == d(expected.toLong()) && c.awakeDuration == d(80L - expected))
            }
        },
    )
    for ((name, test) in tests) { try { test(); println("PASS $name") } catch (e: Throwable) { throw IllegalStateException("FAIL $name", e) } }
    println("SLEEP_HISTORY_RESULT ${tests.size} PASS / 0 FAIL; random partitions 11000")
}
