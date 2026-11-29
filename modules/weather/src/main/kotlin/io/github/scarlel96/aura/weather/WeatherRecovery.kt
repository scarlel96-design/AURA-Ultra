package io.github.scarlel96.aura.weather

import io.github.scarlel96.aura.cache.*

enum class WeatherProvider { KMA, OPEN_METEO }

/** Use opaque synthetic identifiers only. No authority or actual location is implied. */
data class WeatherStream(val locationId: String, val streamId: String) {
    init { require(locationId.isNotBlank() && locationId.length <= 128 && streamId.isNotBlank() && streamId.length <= 128) }
}

data class WeatherCacheKey(val stream: WeatherStream, val provider: WeatherProvider)
data class WeatherCacheMetadata(val key: WeatherCacheKey, val condition: CacheCondition)

class WeatherAttempt internal constructor(val key: WeatherCacheKey, internal val receipt: AttemptReceipt)

sealed interface WeatherPoll {
    data class Start(val attempt: WeatherAttempt) : WeatherPoll
    data class Wait(val dueTickMillis: Long) : WeatherPoll
    data object Paused : WeatherPoll
    data object InFlight : WeatherPoll
    data class End(val recovery: RecoveryPoll.End, val scopeBlocked: Boolean = false) : WeatherPoll
}

sealed interface WeatherOutcome {
    data object Success : WeatherOutcome
    data class Failed(val failure: ProviderFailure, val retryAfterSeconds: String? = null, val jitterMillis: Long = 0) : WeatherOutcome
}

sealed interface WeatherCompletion {
    data object Ignored : WeatherCompletion
    data class Blocked(val end: WeatherPoll.End) : WeatherCompletion
    data class Applied(val failure: ProviderFailure?, val nextProvider: WeatherProvider?, val cache: CacheFallback?, val end: WeatherPoll.End?) : WeatherCompletion
}

/**
 * Coordinate one finite synthetic recovery episode. Serialize all calls.
 * Share one retry budget and clock across providers. Never reset on a switch.
 * Scope is a caller classification, not permission. Do not use protected data.
 * Recheck readiness, identity, freshness and actual authority in the real adapter.
 */
class WeatherRecovery(
    private val stream: WeatherStream,
    policy: RetryPolicy,
    deadlineExclusive: Long,
    private val alternateEnabled: Boolean,
    private val allowStale: Boolean,
) {
    private val episode = RecoveryEpisode(policy, deadlineExclusive)
    private var provider = WeatherProvider.KMA
    private var active: WeatherAttempt? = null
    private var scopeBlocked = false

    fun poll(nowTickMillis: Long, ready: Boolean, scope: CacheScope): WeatherPoll {
        if (scopeBlocked || scope != CacheScope.UNPROTECTED) return blockScope()
        return when (val result = episode.poll(nowTickMillis, ready)) {
            is RecoveryPoll.Start -> WeatherPoll.Start(WeatherAttempt(WeatherCacheKey(stream, provider), result.receipt).also { active = it })
            is RecoveryPoll.Wait -> WeatherPoll.Wait(result.dueTickMillis)
            RecoveryPoll.Paused -> WeatherPoll.Paused
            RecoveryPoll.InFlight -> WeatherPoll.InFlight
            is RecoveryPoll.End -> finish(result)
        }
    }

    /** Consume only the active attempt. Return metadata, never cached or live payloads. */
    fun complete(attempt: WeatherAttempt, nowTickMillis: Long, scope: CacheScope, outcome: WeatherOutcome, cache: WeatherCacheMetadata? = null): WeatherCompletion {
        if (scopeBlocked || scope != CacheScope.UNPROTECTED) return WeatherCompletion.Blocked(blockScope())
        if (active !== attempt) return WeatherCompletion.Ignored
        active = null
        val failed = outcome as? WeatherOutcome.Failed
        val result = if (failed == null) AttemptOutcome.Success else mapFailure(failed)
        if (!episode.complete(attempt.receipt, nowTickMillis, result)) return WeatherCompletion.Ignored
        val stopped = (episode.poll(nowTickMillis, false) as? RecoveryPoll.End)?.let { finish(it) }
        val retryable = result is AttemptOutcome.Failure &&
            (result.kind == RetryFailure.TRANSIENT_TRANSPORT || result.kind == RetryFailure.RATE_LIMITED) && result.jitterMillis >= 0
        val cacheAllowed = retryable && (stopped == null || stopped.recovery.retryStop == RetryStop.RETRY_BUDGET)
        val choice = if (cacheAllowed && failed != null && cache?.key == attempt.key) {
            chooseOfflineFallback(scope, failed.failure, cache.condition, allowStale)
        } else null
        // Keep rate-limit and offline retries on the current provider. Never switch on denial.
        if (stopped == null && retryable && alternateEnabled && provider == WeatherProvider.KMA &&
            failed?.failure in setOf(ProviderFailure.TIMEOUT, ProviderFailure.CONNECTION_LOST, ProviderFailure.SERVER_TEMPORARY)) {
            provider = WeatherProvider.OPEN_METEO
        }
        return WeatherCompletion.Applied(failed?.failure, if (stopped == null) provider else null, choice, stopped)
    }

    fun cancel(): WeatherPoll.End = finish(episode.cancel())

    private fun mapFailure(failed: WeatherOutcome.Failed): AttemptOutcome.Failure =
        when (val action = classifyProviderFailure(failed.failure, failed.retryAfterSeconds)) {
            FailureAction.WaitForConnectivity -> {
                // Treat an interrupted attempt as a failure in the shared finite budget.
                // The adapter keeps readiness false until connectivity returns.
                if (failed.retryAfterSeconds != null) AttemptOutcome.Failure(RetryFailure.INVALID_RESPONSE)
                else AttemptOutcome.Failure(RetryFailure.TRANSIENT_TRANSPORT, jitterMillis = failed.jitterMillis)
            }
            is FailureAction.Complete -> action.outcome.copy(jitterMillis = failed.jitterMillis)
        }

    private fun blockScope(): WeatherPoll.End {
        scopeBlocked = true
        return finish(episode.cancel())
    }

    private fun finish(end: RecoveryPoll.End): WeatherPoll.End {
        active = null
        return WeatherPoll.End(end, scopeBlocked)
    }
}
