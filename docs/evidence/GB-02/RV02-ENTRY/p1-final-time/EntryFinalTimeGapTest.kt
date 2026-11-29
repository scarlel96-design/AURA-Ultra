package io.github.scarlel96.aura.intelligence

import io.github.scarlel96.aura.domain.AuthorityCoordinator
import io.github.scarlel96.aura.domain.AuthorityOutcome
import io.github.scarlel96.aura.domain.AuthorityRequest
import io.github.scarlel96.aura.domain.AuthorityScope
import io.github.scarlel96.aura.domain.AuthoritySession
import io.github.scarlel96.aura.domain.DomainParse
import io.github.scarlel96.aura.domain.Observation
import io.github.scarlel96.aura.domain.ObservationKind
import io.github.scarlel96.aura.domain.ObservationStatus
import io.github.scarlel96.aura.domain.SourceId
import io.github.scarlel96.aura.domain.TrustedCheckResult
import java.time.Instant
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull

/**
 * Scratch-only probe. This class is not part of the registered 124 inventory.
 * Acceptance condition: after a later successful final read, an earlier tick
 * that is still at or after acceptedAt fails closed, without an authority change.
 */
class EntryFinalTimeGapTest {
    @Test
    fun laterFinalReadThenEarlierTickAtOrAfterAcceptedAt() {
        val coordinator = coordinator()
        val health = scope("health")
        val pulse = request("pulse")
        val boundary = ProtectedBoundary(coordinator, listOf(health to pulse))
        val capability = grant(coordinator, health, pulse)
        val acceptedAt = Instant.parse("2026-11-28T00:10:00Z")
        val laterTick = Instant.parse("2026-11-28T01:00:00Z")
        val earlierTick = Instant.parse("2026-11-28T00:30:00Z")
        val started = boundary.begin(capability, health, pulse)
        assertEquals(ProtectionOutcome.ACCEPTED, started.outcome, started.issue?.name)
        val accepted = boundary.accept(
            checkNotNull(started.receipt),
            observed(12.0),
            1,
            acceptedAt,
            ResultProvenance.CURRENT,
        )
        assertEquals(ProtectionOutcome.ACCEPTED, accepted.outcome, accepted.issue?.name)
        assertNull(accepted.record)
        val committed = boundary.commit(checkNotNull(accepted.receipt), health, pulse, acceptedAt)
        assertEquals(
            ProtectionOutcome.PUBLISHED,
            committed.outcome,
            committed.issue?.name ?: committed.withdrawal?.reason?.name,
        )
        val later = boundary.read(health, pulse, laterTick)
        assertEquals(ProtectionOutcome.PUBLISHED, later.outcome, later.withdrawal?.reason?.name)
        assertEquals(12.0, later.record?.payload()?.value)
        val generation = coordinator.view(health).generation
        val earlier = boundary.read(health, pulse, earlierTick)
        assertEquals(
            ProtectionOutcome.WITHDRAWN,
            earlier.outcome,
            "expected fail-closed monotonic final time; acceptedAt=$acceptedAt later=$laterTick earlier=$earlierTick " +
                "actual=${earlier.outcome} issue=${earlier.issue} reason=${earlier.withdrawal?.reason} " +
                "value=${earlier.record?.payload()?.value} generation=${coordinator.view(health).generation} " +
                "acceptedGeneration=$generation",
        )
        assertEquals(WithdrawalReason.CLOCK_ROLLBACK, earlier.withdrawal?.reason)
        assertEquals(generation, coordinator.view(health).generation)
        assertNull(earlier.record)
    }

    private fun coordinator(): AuthorityCoordinator {
        val session = (AuthoritySession.parse("rv02-session") as DomainParse.Accepted).value
        return AuthorityCoordinator.open(session)
    }

    private fun grant(
        coordinator: AuthorityCoordinator,
        scope: AuthorityScope,
        request: AuthorityRequest,
    ): AuthorityCoordinator.AcquisitionCapability {
        val ticket = checkNotNull(coordinator.issueCheck(scope).value)
        assertEquals(AuthorityOutcome.ACCEPTED, coordinator.complete(ticket, TrustedCheckResult.GRANTED).outcome)
        return checkNotNull(coordinator.acquire(scope, request).value)
    }

    private fun scope(category: String): AuthorityScope {
        return (AuthorityScope.parse("synthetic-authority", "synthetic-principal", category) as DomainParse.Accepted).value
    }

    private fun request(stream: String): AuthorityRequest {
        return (AuthorityRequest.parse(stream) as DomainParse.Accepted).value
    }

    private fun observed(value: Double): Observation<Double> {
        val source = (SourceId.parse("synthetic-source") as DomainParse.Accepted).value
        return Observation(
            value = value,
            unit = "1",
            source = source,
            observedAt = Instant.parse("2026-11-28T00:00:00Z"),
            receivedAt = Instant.parse("2026-11-28T00:00:01Z"),
            expiresAt = Instant.parse("2026-11-28T02:00:00Z"),
            status = ObservationStatus.VALID,
            kind = ObservationKind.OBSERVED,
        )
    }
}
