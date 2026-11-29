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
import kotlin.test.assertFailsWith
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

class Rv02ReceiptBoundaryTest {
    @Test
    fun fiveInvalidAttemptsAllowSixthSuccessWithoutRaisingWallTime() {
        val h = Harness()
        val receipt = h.open(h.grant())
        repeat(5) {
            val decision = if (it == 3) h.accept(receipt, at = EXPIRES)
            else h.accept(receipt, observation = reading(unit = ""))
            assertEquals(if (it == 3) ProtectionIssue.TTL_SEPARATE else ProtectionIssue.INVALID_OBSERVATION, decision.issue)
            assertNull(decision.record)
        }
        assertEquals(ProtectionOutcome.ACCEPTED, h.accept(receipt).outcome)
        assertEquals(ProtectionIssue.STALE_RECEIPT, h.accept(receipt).issue)
        assertEquals(7.0, h.read().record?.payload()?.value)
    }

    @Test
    fun sixthFailureIsTerminalAndDoesNotClearExistingPublication() {
        val h = Harness()
        h.publish(5.0)
        val cap = h.grant()
        val receipt = h.open(cap)
        repeat(5) { assertEquals(ProtectionIssue.INVALID_OBSERVATION, h.accept(receipt, reading(unit = "")).issue) }
        assertEquals(ProtectionIssue.RETRY_EXHAUSTED, h.accept(receipt, reading(unit = "")).issue)
        assertEquals(ProtectionIssue.STALE_RECEIPT, h.accept(receipt).issue)
        assertEquals(ProtectionIssue.DUPLICATE_ACQUISITION, h.boundary.begin(cap, h.health, h.pulse).issue)
        assertEquals(5.0, h.read().record?.payload()?.value)
        assertEquals(AuthorityState.GRANTED, h.coordinator.view(h.health).state)
        assertEquals(8.0, h.publish(8.0, revision = 2).record?.payload()?.value)
    }

    @Test
    fun revisionSupersededIsTerminalWithoutChangingCurrentRecord() {
        val h = Harness()
        val old = h.publish(5.0, revision = 2).record
        val receipt = h.open(h.grant())
        assertEquals(ProtectionIssue.SUPERSEDED, h.accept(receipt, revision = 1).issue)
        assertEquals(ProtectionIssue.STALE_RECEIPT, h.accept(receipt, revision = 3).issue)
        assertTrue(old === h.read().record)
    }

    @Test
    fun openDeadlineIsFixedAndExpiresAtEqualityDespiteRetries() {
        val h = Harness()
        val cap = h.grant()
        val receipt = h.open(cap)
        h.tick = 9
        assertEquals(ProtectionIssue.INVALID_OBSERVATION, h.accept(receipt, reading(unit = "")).issue)
        h.tick = 10
        assertEquals(ProtectionIssue.RECEIPT_EXPIRED, h.accept(receipt).issue)
        h.tick = 11
        assertEquals(ProtectionIssue.STALE_RECEIPT, h.accept(receipt).issue)
        assertEquals(ProtectionIssue.DUPLICATE_ACQUISITION, h.boundary.begin(cap, h.health, h.pulse).issue)
        assertEquals(7.0, h.publish(7.0).record?.payload()?.value)
    }

    @Test
    fun abandonedOpenCanBeReplacedAtDeadlineOnlyByFreshCapability() {
        val h = Harness()
        val old = h.open(h.grant())
        val next = h.grant()
        h.tick = 9
        assertEquals(ProtectionIssue.DUPLICATE_ACQUISITION, h.boundary.begin(next, h.health, h.pulse).issue)
        h.tick = 10
        val active = h.open(next)
        assertEquals(ProtectionIssue.STALE_RECEIPT, h.accept(old).issue)
        assertEquals(ProtectionOutcome.ACCEPTED, h.accept(active).outcome)
        assertEquals(7.0, h.read().record?.payload()?.value)
    }

    @Test
    fun pendingAtDeadlineWithdrawsWithoutFallingBackToOldPublication() {
        val h = Harness()
        val previous = assertNotNull(h.publish(5.0).record)
        h.tick = 1
        val receipt = h.open(h.grant())
        h.tick = 10
        assertEquals(ProtectionOutcome.ACCEPTED, h.accept(receipt, revision = 2).outcome)
        assertEquals(ProtectionIssue.STALE_RECEIPT, h.boundary.commit(previous, h.health, h.pulse, REF).issue)
        h.tick = 11
        val withdrawn = h.read()
        assertEquals(ProtectionOutcome.WITHDRAWN, withdrawn.outcome)
        assertEquals(WithdrawalReason.RECEIPT_EXPIRED, withdrawn.withdrawal?.reason)
        assertNull(withdrawn.record)
        assertEquals(ProtectionIssue.STALE_RECEIPT, h.boundary.commit(receipt, h.health, h.pulse, REF).issue)
        assertEquals(WithdrawalReason.RECEIPT_EXPIRED, h.read().withdrawal?.reason)
    }

    @Test
    fun publicationAtLastTickSurvivesReceiptDeadlineUntilObservationTtl() {
        val h = Harness()
        val receipt = h.open(h.grant())
        h.tick = 9
        assertEquals(ProtectionOutcome.ACCEPTED, h.accept(receipt).outcome)
        assertEquals(7.0, h.read().record?.payload()?.value)
        h.tick = 10
        assertEquals(7.0, h.read(MID).record?.payload()?.value)
        assertEquals(WithdrawalReason.EXPIRED, h.read(EXPIRES).withdrawal?.reason)
        val tooEarly = h.open(h.grant())
        assertEquals(ProtectionIssue.CLOCK_ROLLBACK, h.accept(tooEarly, at = REF).issue)
        assertEquals(8.0, h.publish(8.0, at = MID, expires = LATER).record?.payload()?.value)
    }

    @Test
    fun exactOldGaitReadAt0010WithdrawsAfter0200WithoutTouchingPulse() {
        val h = Harness()
        val currentGait = h.grant(h.gait)
        val gait = h.open(currentGait, h.gait)
        assertEquals(ProtectionOutcome.ACCEPTED, h.accept(gait, reading(3.0, expires = LATER)).outcome)
        assertEquals(3.0, h.read(EXPIRES, h.gait).record?.payload()?.value)
        assertEquals(5.0, h.publish(5.0).record?.payload()?.value)
        val old = h.read(REF, h.gait)
        assertEquals(ProtectionOutcome.WITHDRAWN, old.outcome)
        assertEquals(WithdrawalReason.CLOCK_ROLLBACK, old.withdrawal?.reason)
        assertEquals(currentGait.generation, old.withdrawal?.generation)
        assertEquals(currentGait.generation, h.coordinator.view(h.health).generation)
        assertNull(old.record)
        assertEquals(5.0, h.read().record?.payload()?.value)
        assertEquals(WithdrawalReason.CLOCK_ROLLBACK, h.read(EXPIRES, h.gait).withdrawal?.reason)
    }

    @Test
    fun cancelledOpenPreservesPublicationAndCancelledPendingWithdraws() {
        val h = Harness()
        assertEquals(3.0, h.publish(3.0).record?.payload()?.value)
        val cap = h.grant()
        val open = h.open(cap)
        assertEquals(ProtectionIssue.RECEIPT_CANCELLED, h.boundary.cancel(open).issue)
        assertEquals(ProtectionIssue.STALE_RECEIPT, h.boundary.cancel(open).issue)
        assertEquals(ProtectionIssue.STALE_RECEIPT, h.accept(open).issue)
        assertEquals(3.0, h.read().record?.payload()?.value)
        val next = h.open(h.grant())
        assertEquals(ProtectionOutcome.ACCEPTED, h.accept(next, revision = 2).outcome)
        assertEquals(ProtectionIssue.STALE_RECEIPT, h.boundary.cancel(open).issue)
        val cancelled = h.boundary.cancel(next)
        assertEquals(WithdrawalReason.RECEIPT_CANCELLED, cancelled.withdrawal?.reason)
        assertNull(cancelled.record)
        assertNull(h.read().record)
        assertEquals(AuthorityState.GRANTED, h.coordinator.view(h.health).state)
    }

    @Test
    fun missingUnknownAndForeignProvenanceFailClosed() {
        val h = Harness()
        val other = h.newBoundary()
        val first = h.open(h.grant())
        assertEquals(ProtectionIssue.FOREIGN_RECORD, other.accept(first, reading(), 1, REF, ResultProvenance.CURRENT).issue)
        assertEquals(ProtectionIssue.FOREIGN_RECORD, other.cancel(first).issue)
        assertEquals(ProtectionIssue.PROVENANCE_REJECTED, h.accept(first, provenance = null).issue)
        assertEquals(ProtectionIssue.STALE_RECEIPT, h.accept(first).issue)
        val second = h.open(h.grant())
        assertEquals(ProtectionIssue.PROVENANCE_REJECTED, h.accept(second, provenance = ResultProvenance.UNKNOWN).issue)
        assertEquals(ProtectionIssue.STALE_RECEIPT, h.accept(second).issue)
        assertNull(h.read().record)
    }

    @Test
    fun monotonicRegressionAndClockFailureCloseTheAffectedReceipt() {
        val h = Harness()
        h.tick = 6
        val first = h.open(h.grant())
        h.tick = 5
        assertEquals(ProtectionIssue.RECEIPT_CLOCK_INVALID, h.accept(first).issue)
        h.tick = 6
        assertEquals(ProtectionIssue.STALE_RECEIPT, h.accept(first).issue)
        val second = h.open(h.grant())
        assertEquals(ProtectionOutcome.ACCEPTED, h.accept(second).outcome)
        h.clockError = true
        assertEquals(WithdrawalReason.RECEIPT_CLOCK_INVALID, h.read().withdrawal?.reason)
        h.clockError = false
        assertEquals(7.0, h.publish(7.0).record?.payload()?.value)
    }

    @Test
    fun deadlineOverflowDoesNotConsumeOrderOrCapability() {
        val h = Harness()
        val cap = h.grant()
        h.tick = Long.MAX_VALUE - 9
        assertEquals(ProtectionIssue.RECEIPT_DEADLINE_OVERFLOW, h.boundary.begin(cap, h.health, h.pulse).issue)
        assertEquals(1L, h.boundary.peekNextOrder(h.health, h.pulse))
        assertTrue(h.coordinator.permits(cap, h.health, h.pulse))
        val max = Harness()
        max.tick = Long.MAX_VALUE - 10
        val receipt = max.open(max.grant())
        max.tick = Long.MAX_VALUE - 1
        assertEquals(ProtectionOutcome.ACCEPTED, max.accept(receipt).outcome)
        max.tick = Long.MAX_VALUE
        assertEquals(WithdrawalReason.RECEIPT_EXPIRED, max.read().withdrawal?.reason)
        assertFailsWith<IllegalArgumentException> { max.newBoundary(lifetime = 0) }
    }

    @Test
    fun repeatedFaultReplacesFenceAndRejectsPreviouslyEqualAcquisitionOnlyInItsStream() {
        val h = Harness()
        val first = h.grant()
        val sibling = h.grant(h.gait)
        assertEquals(WithdrawalReason.STREAM_ERROR, h.fault().withdrawal?.reason)
        assertEquals(ProtectionIssue.FAULT_FENCE, h.boundary.begin(first, h.health, h.pulse).issue)
        val equal = h.grant()
        assertEquals(WithdrawalReason.STREAM_ERROR, h.fault().withdrawal?.reason)
        assertEquals(ProtectionIssue.FAULT_FENCE, h.boundary.begin(equal, h.health, h.pulse).issue)
        val gait = h.open(sibling, h.gait)
        assertEquals(ProtectionOutcome.ACCEPTED, h.accept(gait, reading(3.0)).outcome)
        assertEquals(3.0, h.read(request = h.gait).record?.payload()?.value)
        assertEquals(7.0, h.publish(7.0).record?.payload()?.value)
    }

    @Test
    fun staleFaultReceiptAndContextCannotClearNewGeneration() {
        val h = Harness()
        assertEquals(5.0, h.publish(5.0, at = MID).record?.payload()?.value)
        val oldReceipt = h.open(h.grant())
        val oldFault = h.boundary.captureStreamFaultContext(h.health, h.pulse)
        h.coordinator.invalidate(h.health)
        val current = h.open(h.grant())
        assertEquals(ProtectionIssue.STALE_FAULT, h.boundary.noteStreamFault(oldFault, ObservationStatus.ERROR).issue)
        assertEquals(ProtectionIssue.STALE_RECEIPT, h.boundary.cancel(oldReceipt).issue)
        assertEquals(ProtectionIssue.STALE_RECEIPT, h.accept(oldReceipt).issue)
        assertEquals(ProtectionOutcome.ACCEPTED, h.accept(current, at = MID).outcome)
        assertEquals(7.0, h.read(MID).record?.payload()?.value)
        assertEquals(ProtectionIssue.FOREIGN_FAULT, h.boundary.noteStreamFault(object : StreamFaultContext {}, ObservationStatus.ERROR).issue)
        val foreign = h.newBoundary().captureStreamFaultContext(h.health, h.pulse)
        assertEquals(ProtectionIssue.FOREIGN_FAULT, h.boundary.noteStreamFault(foreign, ObservationStatus.ERROR).issue)
        assertEquals(7.0, h.read(MID).record?.payload()?.value)
    }

    @Test
    fun invalidAndReplayedFaultContextsDoNotAlterLatestFence() {
        val h = Harness()
        val old = h.boundary.captureStreamFaultContext(h.health, h.pulse)
        val cap = h.grant()
        val current = h.boundary.captureStreamFaultContext(h.health, h.pulse)
        assertEquals(ProtectionIssue.STALE_FAULT, h.boundary.noteStreamFault(old, ObservationStatus.ERROR).issue)
        assertEquals(ProtectionIssue.INVALID_OBSERVATION, h.boundary.noteStreamFault(current, ObservationStatus.DENIED).issue)
        assertEquals(WithdrawalReason.STREAM_UNAVAILABLE, h.boundary.noteStreamFault(current, ObservationStatus.UNAVAILABLE).withdrawal?.reason)
        assertEquals(ProtectionIssue.STALE_FAULT, h.boundary.noteStreamFault(current, ObservationStatus.ERROR).issue)
        assertEquals(ProtectionIssue.FAULT_FENCE, h.boundary.begin(cap, h.health, h.pulse).issue)
        assertEquals(WithdrawalReason.STREAM_UNAVAILABLE, h.read().withdrawal?.reason)
    }

    @Test
    fun maximumDomainIssueIsStillFencedAndNeverReused() {
        val h = Harness()
        h.grant()
        val records = AuthorityCoordinator::class.java.getDeclaredField("records").apply { isAccessible = true }
        val record = checkNotNull((records.get(h.coordinator) as Map<*, *>)[h.health])
        record.javaClass.getDeclaredField("nextAcquisition").apply { isAccessible = true }.setLong(record, Long.MAX_VALUE)
        val cap = h.grant()
        assertEquals(Long.MAX_VALUE, cap.acquisitionId)
        assertEquals(WithdrawalReason.STREAM_ERROR, h.fault().withdrawal?.reason)
        assertTrue(h.coordinator.permits(cap, h.health, h.pulse))
        assertEquals(ProtectionIssue.FAULT_FENCE, h.boundary.begin(cap, h.health, h.pulse).issue)
        assertNull(h.coordinator.acquire(h.health, h.pulse).value)
        assertEquals(ProtectionIssue.NOT_PERMITTED, h.boundary.begin(cap, h.health, h.pulse).issue)
    }

    private class Harness {
        private val session = (AuthoritySession.parse("r03-session") as DomainParse.Accepted).value
        val coordinator = AuthorityCoordinator.open(session)
        val health = (AuthorityScope.parse("test-authority", "test-principal", "health") as DomainParse.Accepted).value
        val pulse = (AuthorityRequest.parse("pulse") as DomainParse.Accepted).value
        val gait = (AuthorityRequest.parse("gait") as DomainParse.Accepted).value
        var tick = 0L
        var clockError = false
        val boundary = newBoundary()

        fun newBoundary(lifetime: Long = 10): ProtectedBoundary =
            ProtectedBoundary(coordinator, listOf(health to pulse, health to gait), {
                check(!clockError)
                tick
            }, lifetime)

        fun grant(request: AuthorityRequest = pulse): AuthorityCoordinator.AcquisitionCapability {
            val ticket = checkNotNull(coordinator.issueCheck(health).value)
            assertEquals(AuthorityOutcome.ACCEPTED, coordinator.complete(ticket, TrustedCheckResult.GRANTED).outcome)
            return checkNotNull(coordinator.acquire(health, request).value)
        }

        fun open(cap: AuthorityCoordinator.AcquisitionCapability, request: AuthorityRequest = pulse): ProtectedReceipt {
            val start = boundary.begin(cap, health, request)
            assertEquals(ProtectionOutcome.ACCEPTED, start.outcome, start.issue?.name)
            return assertNotNull(start.receipt)
        }

        fun accept(
            receipt: ProtectedReceipt,
            observation: Observation<*> = reading(),
            revision: Long = 1,
            at: Instant = REF,
            provenance: ResultProvenance? = ResultProvenance.CURRENT,
        ): ProtectionDecision = boundary.accept(receipt, observation, revision, at, provenance)

        fun read(at: Instant = REF, request: AuthorityRequest = pulse): ProtectionDecision =
            boundary.read(health, request, at)

        fun publish(value: Double, revision: Long = 1, at: Instant = REF, expires: Instant = EXPIRES): ProtectionDecision {
            val decision = accept(open(grant()), reading(value, expires = expires), revision, at)
            assertEquals(ProtectionOutcome.ACCEPTED, decision.outcome, decision.issue?.name)
            return read(at)
        }

        fun fault(): ProtectionDecision =
            boundary.noteStreamFault(boundary.captureStreamFaultContext(health, pulse), ObservationStatus.ERROR)
    }

    private companion object {
        val REF: Instant = Instant.parse("2026-11-28T00:10:00Z")
        val MID: Instant = Instant.parse("2026-11-28T01:00:00Z")
        val EXPIRES: Instant = Instant.parse("2026-11-28T02:00:00Z")
        val LATER: Instant = Instant.parse("2026-11-28T04:00:00Z")

        fun reading(value: Double = 7.0, unit: String = "1", expires: Instant = EXPIRES): Observation<Double> =
            Observation(
                value = value,
                unit = unit,
                source = (SourceId.parse("test-source") as DomainParse.Accepted).value,
                observedAt = Instant.parse("2026-11-28T00:00:00Z"),
                receivedAt = Instant.parse("2026-11-28T00:00:01Z"),
                expiresAt = expires,
                status = ObservationStatus.VALID,
                kind = ObservationKind.OBSERVED,
            )
    }
}
