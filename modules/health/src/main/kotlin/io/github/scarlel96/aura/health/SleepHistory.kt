package io.github.scarlel96.aura.health

import java.time.Duration
import java.time.Instant

enum class SleepReadState { COMPLETE, EMPTY, DENIED, UNSUPPORTED, ERROR, INCOMPLETE, HISTORY_RESTRICTED, AMBIGUOUS }
enum class SleepReject { WINDOW, STATE_PAYLOAD, SESSION_TIME, FUTURE_SESSION, STAGE_LIMIT, STAGE_TIME, STAGE_CODE, OVERLAP }

data class DecodedSleepStage(val start: Instant, val end: Instant, val code: Int)
class DecodedSleepSession(val start: Instant, val end: Instant, val stages: List<DecodedSleepStage>)

sealed interface SleepHistoryResult {
    data class Rejected(val reason: SleepReject) : SleepHistoryResult
    data class NoValue(val state: SleepReadState) : SleepHistoryResult
    class Candidate internal constructor(
        val start: Instant, val end: Instant, val sessionDuration: Duration,
        val asleepDuration: Duration?, val awakeDuration: Duration?,
        val unknownStageDuration: Duration, val unrecordedDuration: Duration,
    ) : SleepHistoryResult
}

private const val MAX_STAGES = 4096

/**
 * Inspect one completed Health Connect session, not a cross-origin total.
 * The caller owns selection, pagination, history access, and authorization.
 * Pass a stable decoded input. This function does not grant access or publication.
 */
fun inspectSleepHistory(window: HealthWindow, referenceTime: Instant, state: SleepReadState,
    session: DecodedSleepSession?): SleepHistoryResult {
    fun reject(reason: SleepReject) = SleepHistoryResult.Rejected(reason)
    if (window.start >= window.endExclusive) return reject(SleepReject.WINDOW)
    if (state != SleepReadState.COMPLETE) {
        if (session != null) return reject(SleepReject.STATE_PAYLOAD)
        return SleepHistoryResult.NoValue(state)
    }
    if (session == null) return reject(SleepReject.STATE_PAYLOAD)
    if (session.start >= session.end || session.start < window.start || session.end > window.endExclusive) {
        return reject(SleepReject.SESSION_TIME)
    }
    if (session.end > referenceTime) return reject(SleepReject.FUTURE_SESSION)
    if (session.stages.size > MAX_STAGES) return reject(SleepReject.STAGE_LIMIT)
    val stages = session.stages.sortedBy { it.start }
    val total = Duration.between(session.start, session.end)
    var cursor = session.start
    var asleep = Duration.ZERO
    var awake = Duration.ZERO
    var unknown = Duration.ZERO
    var gap = Duration.ZERO
    for (stage in stages) {
        if (stage.start >= stage.end || stage.start < session.start || stage.end > session.end) {
            return reject(SleepReject.STAGE_TIME)
        }
        if (stage.start < cursor) return reject(SleepReject.OVERLAP)
        gap = gap.plus(Duration.between(cursor, stage.start))
        val duration = Duration.between(stage.start, stage.end)
        when (stage.code) {
            0 -> unknown = unknown.plus(duration)
            1, 3, 7 -> awake = awake.plus(duration)
            2, 4, 5, 6 -> asleep = asleep.plus(duration)
            else -> return reject(SleepReject.STAGE_CODE)
        }
        cursor = stage.end
    }
    gap = gap.plus(Duration.between(cursor, session.end))
    val classified = gap.isZero && unknown.isZero
    return SleepHistoryResult.Candidate(session.start, session.end, total,
        if (classified) asleep else null, if (classified) awake else null, unknown, gap)
}
