package io.github.scarlel96.aura.intelligence

import io.github.scarlel96.aura.domain.AuthorityCoordinator
import io.github.scarlel96.aura.domain.AuthorityOutcome
import io.github.scarlel96.aura.domain.AuthorityRequest
import io.github.scarlel96.aura.domain.AuthorityScope
import io.github.scarlel96.aura.domain.AuthoritySession
import io.github.scarlel96.aura.domain.AuthorityState
import io.github.scarlel96.aura.domain.DomainParse
import io.github.scarlel96.aura.domain.Observation
import io.github.scarlel96.aura.domain.ObservationKind
import io.github.scarlel96.aura.domain.ObservationStatus
import io.github.scarlel96.aura.domain.SourceId
import io.github.scarlel96.aura.domain.TrustedCheckResult
import java.time.Instant
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

/**
 * Scratch-only probe. This class is not part of the registered 124 inventory.
 * Invalid screen rejection and provenance rejection are recorded as observed policy.
 * A pre-fault capability that is first begun after the fault is expected to fail closed.
 */
class EntryCompletionSemanticsTest {
    @Test
    fun invalidRejectionLeavesReceiptForSecondAccept() {
        val coordinator = coordinator()
        val health = scope("health")
        val pulse = request("pulse")
        val boundary = ProtectedBoundary(coordinator, listOf(health to pulse))
        val capability = grant(coordinator, health, pulse)
        val started = boundary.begin(capability, health, pulse)
        assertEquals(ProtectionOutcome.ACCEPTED, started.outcome, started.issue?.name)
        val receipt = checkNotNull(started.receipt)
        val first = boundary.accept(receipt, observed(1.0, unit = ""), 1, reference(), ResultProvenance.CURRENT)
        assertEquals(ProtectionOutcome.REJECTED, first.outcome, "${first.outcome}/${first.issue}")
        assertEquals(ProtectionIssue.INVALID_OBSERVATION, first.issue)
        val second = boundary.accept(receipt, observed(2.0), 1, reference(), ResultProvenance.CURRENT)
        assertEquals(
            ProtectionOutcome.ACCEPTED,
            second.outcome,
            "observed second accept after invalid rejection; actual=${second.outcome} issue=${second.issue}",
        )
        val published = boundary.read(health, pulse, reference())
        assertEquals(ProtectionOutcome.PUBLISHED, published.outcome, published.withdrawal?.reason?.name)
        assertEquals(2.0, published.record?.payload()?.value)
        assertEquals(capability.acquisitionId, published.record?.acquisitionId)
    }

    @Test
    fun historicalProvenanceConsumesReceipt() {
        val coordinator = coordinator()
        val health = scope("health")
        val pulse = request("pulse")
        val boundary = ProtectedBoundary(coordinator, listOf(health to pulse))
        val capability = grant(coordinator, health, pulse)
        val started = boundary.begin(capability, health, pulse)
        val receipt = checkNotNull(started.receipt)
        val first = boundary.accept(receipt, observed(1.0), 1, reference(), ResultProvenance.HISTORICAL)
        assertEquals(ProtectionOutcome.REJECTED, first.outcome)
        assertEquals(ProtectionIssue.PROVENANCE_REJECTED, first.issue)
        val second = boundary.accept(receipt, observed(2.0), 1, reference(), ResultProvenance.CURRENT)
        assertEquals(ProtectionOutcome.REJECTED, second.outcome, "${second.outcome}/${second.issue}")
        assertEquals(ProtectionIssue.STALE_RECEIPT, second.issue)
        assertEquals(ProtectionIssue.ABSENT, boundary.read(health, pulse, reference()).issue)
        assertTrue(coordinator.permits(capability, health, pulse))
    }

    @Test
    fun preFaultCapabilityFirstBeginAfterFaultFailsClosed() {
        val coordinator = coordinator()
        val health = scope("health")
        val pulse = request("pulse")
        val boundary = ProtectedBoundary(coordinator, listOf(health to pulse))
        val capability = grant(coordinator, health, pulse)
        val generation = coordinator.view(health).generation
        assertEquals(AuthorityState.GRANTED, coordinator.view(health).state)
        val fault = boundary.noteStreamFault(health, pulse, ObservationStatus.ERROR)
        assertEquals(ProtectionOutcome.WITHDRAWN, fault.outcome)
        assertEquals(WithdrawalReason.STREAM_ERROR, fault.withdrawal?.reason)
        assertEquals(generation, coordinator.view(health).generation)
        assertEquals(AuthorityState.GRANTED, coordinator.view(health).state)
        assertTrue(coordinator.permits(capability, health, pulse))
        val started = boundary.begin(capability, health, pulse)
        assertEquals(
            ProtectionOutcome.REJECTED,
            started.outcome,
            "pre-fault capability first begun after the fault must fail closed; actual=${started.outcome} " +
                "issue=${started.issue} generation=${coordinator.view(health).generation}",
        )
    }

    @Test
    fun capabilityAcquiredAfterFaultCanBegin() {
        val coordinator = coordinator()
        val health = scope("health")
        val pulse = request("pulse")
        val boundary = ProtectedBoundary(coordinator, listOf(health to pulse))
        val fault = boundary.noteStreamFault(health, pulse, ObservationStatus.ERROR)
        assertEquals(WithdrawalReason.STREAM_ERROR, fault.withdrawal?.reason)
        val capability = grant(coordinator, health, pulse)
        assertTrue(coordinator.permits(capability, health, pulse))
        val started = boundary.begin(capability, health, pulse)
        assertEquals(ProtectionOutcome.ACCEPTED, started.outcome, started.issue?.name)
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

    private fun reference(): Instant = Instant.parse("2026-11-28T00:10:00Z")

    private fun observed(value: Double, unit: String = "1"): Observation<Double> {
        val source = (SourceId.parse("synthetic-source") as DomainParse.Accepted).value
        return Observation(
            value = value,
            unit = unit,
            source = source,
            observedAt = Instant.parse("2026-11-28T00:00:00Z"),
            receivedAt = Instant.parse("2026-11-28T00:00:01Z"),
            expiresAt = Instant.parse("2026-11-28T02:00:00Z"),
            status = ObservationStatus.VALID,
            kind = ObservationKind.OBSERVED,
        )
    }
}
