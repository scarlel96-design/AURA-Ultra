package io.github.scarlel96.aura.intelligence

import io.github.scarlel96.aura.audit.main as auditProbe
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
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertSame
import kotlin.test.assertTrue

class Rv04FaultOrderTest {
    @Test
    fun independentImmediateControl() = auditProbe(arrayOf("control"))

    @Test
    fun independentLateContextDoesNotWithdrawFreshPublication() = auditProbe(arrayOf("late-context"))

    @Test
    fun independentEventFenceAllowsAcquisitionBetweenCaptureAndNote() = auditProbe(arrayOf("event-fence"))

    @Test
    fun oldCapabilityThatPublishesAfterCaptureIsWithdrawn() {
        val h = Harness()
        val pre = h.acquire()
        val event = h.capture()
        val old = h.publish(pre, 3.0)
        val withdrawn = h.apply(event)
        assertEquals(WithdrawalReason.STREAM_ERROR, withdrawn.withdrawal?.reason)
        assertEquals(old.order, withdrawn.withdrawal?.order)
        assertEquals(pre.generation, withdrawn.withdrawal?.generation)
        assertNull(h.read().record)
        assertEquals(ProtectionIssue.STALE_RECEIPT, h.boundary.commit(old, h.health, h.pulse, REF).issue)
        val fresh = h.publish(h.acquire(), 7.0)
        assertTrue(fresh.order > old.order)
    }

    @Test
    fun preEventOpenAndPendingDoNotSurviveDelayedFault() {
        for (complete in listOf(false, true)) {
            val h = Harness()
            val pre = h.acquire()
            val receipt = h.open(pre)
            val event = h.capture()
            if (complete) assertEquals(ProtectionOutcome.ACCEPTED, h.accept(receipt, 3.0).outcome)
            val withdrawal = assertNotNull(h.apply(event).withdrawal)
            assertEquals(receipt.order, withdrawal.order)
            assertEquals(pre.generation, withdrawal.generation)
            assertEquals(ProtectionIssue.STALE_RECEIPT, h.accept(receipt, 4.0).issue)
            assertNull(h.read().record)
            assertEquals(7.0, h.publish(h.acquire(), 7.0).payload().value)
        }
    }

    @Test
    fun mixedOldPublicationAndFreshOpenWithdrawsOnlyOldOrder() {
        val h = Harness()
        val old = h.publish(h.acquire(), 3.0, rev = 5, at = MID)
        val event = h.capture()
        val fresh = h.open(h.acquire())
        val withdrawn = h.apply(event)
        assertEquals(old.order, withdrawn.withdrawal?.order)
        assertTrue(fresh.order > assertNotNull(withdrawn.withdrawal).order)
        assertNull(h.read(MID).record)
        assertEquals(ProtectionIssue.STALE_RECEIPT, h.boundary.commit(old, h.health, h.pulse, MID).issue)
        assertEquals(ProtectionOutcome.ACCEPTED, h.accept(fresh, 7.0, rev = 1, at = MID).outcome)
        assertEquals(7.0, h.read(MID).record?.payload()?.value)
    }

    @Test
    fun mixedOldPublicationAndFreshPendingPreserveNewCursorAndFinalTime() {
        val h = Harness()
        val old = h.publish(h.acquire(), 3.0)
        val event = h.capture()
        val fresh = h.open(h.acquire())
        assertEquals(ProtectionOutcome.ACCEPTED, h.accept(fresh, 7.0, rev = 2, at = MID).outcome)
        val withdrawn = h.apply(event)
        assertEquals(old.order, withdrawn.withdrawal?.order)
        assertTrue(fresh.order > assertNotNull(withdrawn.withdrawal).order)
        assertEquals(ProtectionIssue.STALE_RECEIPT, h.boundary.commit(old, h.health, h.pulse, MID).issue)
        assertEquals(7.0, h.read(MID).record?.payload()?.value)
        val later = h.open(h.acquire())
        assertEquals(ProtectionIssue.SUPERSEDED, h.accept(later, 8.0, rev = 2, at = MID).issue)
        val rollback = h.read(REF)
        assertEquals(WithdrawalReason.CLOCK_ROLLBACK, rollback.withdrawal?.reason)
        assertNull(rollback.record)
    }

    @Test
    fun pendingWithoutOldPublicationSurvivesWithEarlierTombstone() {
        val h = Harness()
        h.acquire()
        val event = h.capture()
        val receipt = h.open(h.acquire())
        assertEquals(ProtectionOutcome.ACCEPTED, h.accept(receipt, 7.0).outcome)
        assertEquals(0L, h.apply(event).withdrawal?.order)
        assertEquals(receipt.order, h.read().record?.order)
    }

    @Test
    fun faultDoesNotResetNewOpenRetryBudget() {
        val h = Harness()
        h.publish(h.acquire(), 3.0)
        val event = h.capture()
        val receipt = h.open(h.acquire())
        repeat(5) { assertEquals(ProtectionIssue.INVALID_OBSERVATION, h.accept(receipt, 7.0, unit = "").issue) }
        assertEquals(ProtectionOutcome.WITHDRAWN, h.apply(event).outcome)
        assertEquals(ProtectionIssue.RETRY_EXHAUSTED, h.accept(receipt, 7.0, unit = "").issue)
        assertEquals(ProtectionIssue.STALE_RECEIPT, h.accept(receipt, 7.0).issue)
        assertEquals(7.0, h.publish(h.acquire(), 7.0).payload().value)
    }

    @Test
    fun delayedFaultDoesNotExtendFreshPendingDeadlineOrRestoreOldValue() {
        val h = Harness()
        val old = h.publish(h.acquire(), 3.0)
        val event = h.capture()
        h.tick = 1
        val receipt = h.open(h.acquire())
        h.tick = 9
        assertEquals(ProtectionOutcome.ACCEPTED, h.accept(receipt, 7.0, rev = 2).outcome)
        h.tick = 10
        assertEquals(old.order, h.apply(event).withdrawal?.order)
        h.tick = 11
        val expired = h.read()
        assertEquals(WithdrawalReason.RECEIPT_EXPIRED, expired.withdrawal?.reason)
        assertEquals(receipt.order, expired.withdrawal?.order)
        assertNull(expired.record)
        assertEquals(ProtectionIssue.STALE_RECEIPT, h.boundary.commit(old, h.health, h.pulse, REF).issue)
    }

    @Test
    fun mixedOpenRetainsWallTimeAndIndependentObservationTtl() {
        val h = Harness()
        h.publish(h.acquire(), 3.0, at = MID)
        val event = h.capture()
        val early = h.open(h.acquire())
        assertEquals(ProtectionOutcome.WITHDRAWN, h.apply(event).outcome)
        assertEquals(ProtectionIssue.CLOCK_ROLLBACK, h.accept(early, 7.0, at = REF).issue)
        val fresh = h.publish(h.acquire(), 7.0, at = MID)
        val expired = h.read(EXPIRES)
        assertEquals(WithdrawalReason.EXPIRED, expired.withdrawal?.reason)
        assertEquals(fresh.order, expired.withdrawal?.order)
        assertNull(expired.record)
    }

    @Test
    fun delayedFaultCannotOverwriteNewerTerminalTombstone() {
        val h = Harness()
        val old = h.publish(h.acquire(), 3.0)
        val event = h.capture()
        val fresh = h.publish(h.acquire(), 7.0, rev = 2)
        assertTrue(fresh.order > old.order)
        val expired = assertNotNull(h.read(EXPIRES).withdrawal)
        val stale = h.apply(event)
        assertEquals(ProtectionIssue.STALE_FAULT, stale.issue)
        assertNull(stale.withdrawal)
        assertSame(expired, h.read(EXPIRES).withdrawal)
        assertEquals(WithdrawalReason.EXPIRED, expired.reason)
        assertEquals(fresh.order, expired.order)
    }

    @Test
    fun newestContextIsOneShotAndInvalidInputCannotReplaceFence() {
        val h = Harness()
        val pre = h.acquire()
        val older = h.capture()
        val equal = h.acquire()
        val current = h.capture()
        val fresh = h.acquire()
        assertEquals(ProtectionIssue.STALE_FAULT, h.apply(older).issue)
        assertEquals(ProtectionIssue.INVALID_OBSERVATION, h.apply(current, ObservationStatus.DENIED).issue)
        assertEquals(ProtectionIssue.FOREIGN_FAULT, h.apply(object : StreamFaultContext {}).issue)
        assertEquals(WithdrawalReason.STREAM_UNAVAILABLE, h.apply(current, ObservationStatus.UNAVAILABLE).withdrawal?.reason)
        assertEquals(ProtectionIssue.STALE_FAULT, h.apply(current).issue)
        assertEquals(ProtectionIssue.FAULT_FENCE, h.boundary.begin(pre, h.health, h.pulse).issue)
        assertEquals(ProtectionIssue.FAULT_FENCE, h.boundary.begin(equal, h.health, h.pulse).issue)
        assertEquals(7.0, h.publish(fresh, 7.0).payload().value)
    }

    @Test
    fun faultBeforeGrantHasNoFenceAndCannotAffectNextGeneration() {
        val h = Harness()
        val unknown = h.capture()
        val applied = assertNotNull(h.apply(unknown).withdrawal)
        assertEquals(0L, applied.generation)
        assertEquals(AuthorityState.UNKNOWN, h.coordinator.view(h.health).state)
        val lateUngrant = h.capture()
        val fresh = h.acquire()
        assertTrue(fresh.generation > applied.generation)
        assertEquals(7.0, h.publish(fresh, 7.0).payload().value)
        assertEquals(ProtectionIssue.STALE_FAULT, h.apply(lateUngrant).issue)
        assertEquals(7.0, h.read().record?.payload()?.value)
    }

    @Test
    fun staleGenerationAndOwnStreamFaultPreserveSiblingAndOtherScope() {
        val h = Harness()
        h.publish(h.acquire(), 3.0)
        val oldEvent = h.capture()
        h.coordinator.invalidate(h.health)
        val pulse = h.publish(h.acquire(), 7.0)
        val sibling = h.publish(h.acquire(h.health, h.gait), 9.0)
        val other = h.publish(h.acquire(h.steps, h.pulse), 11.0)
        assertEquals(ProtectionIssue.STALE_FAULT, h.apply(oldEvent).issue)
        assertSame(pulse, h.read().record)
        val fault = h.apply(h.capture())
        assertEquals(pulse.generation, fault.withdrawal?.generation)
        assertSame(sibling, h.read(scope = h.health, request = h.gait).record)
        assertSame(other, h.read(scope = h.steps).record)
        assertEquals(pulse.generation, h.coordinator.view(h.health).generation)
    }

    @Test
    fun maximumInboundIssueIsFencedWithoutCounterMutation() {
        val h = Harness()
        h.acquire()
        val records = AuthorityCoordinator::class.java.getDeclaredField("records").apply { isAccessible = true }
        val record = checkNotNull((records.get(h.coordinator) as Map<*, *>)[h.health])
        record.javaClass.getDeclaredField("nextAcquisition").apply { isAccessible = true }.setLong(record, Long.MAX_VALUE)
        val last = h.acquire()
        assertEquals(Long.MAX_VALUE, last.acquisitionId)
        val event = h.capture()
        assertEquals(WithdrawalReason.STREAM_ERROR, h.apply(event).withdrawal?.reason)
        assertTrue(h.coordinator.permits(last, h.health, h.pulse))
        assertEquals(ProtectionIssue.FAULT_FENCE, h.boundary.begin(last, h.health, h.pulse).issue)
        assertNull(h.coordinator.acquire(h.health, h.pulse).value)
    }

    @Test
    fun mixedStateAtMaximumStreamOrderDoesNotWithdrawNewOrder() {
        val h = Harness()
        val old = h.publish(h.acquire(), 3.0)
        val event = h.capture()
        h.boundary.placeOrderAtCeiling(h.health, h.pulse)
        val fresh = h.open(h.acquire())
        assertEquals(Long.MAX_VALUE, fresh.order)
        assertEquals(old.order, h.apply(event).withdrawal?.order)
        assertEquals(ProtectionOutcome.ACCEPTED, h.accept(fresh, 7.0).outcome)
        assertEquals(Long.MAX_VALUE, h.read().record?.order)
        assertEquals(ProtectionIssue.ORDER_LOCKED, h.boundary.begin(h.acquire(), h.health, h.pulse).issue)
    }

    private class Harness {
        private val session = (AuthoritySession.parse("r04-session") as DomainParse.Accepted).value
        val coordinator = AuthorityCoordinator.open(session)
        val health = scope("health")
        val steps = scope("steps")
        val pulse = request("pulse")
        val gait = request("gait")
        var tick = 0L
        val boundary = ProtectedBoundary(coordinator, listOf(health to pulse, health to gait, steps to pulse), { tick }, 10)

        fun capture(): StreamFaultContext = boundary.captureStreamFaultContext(health, pulse)

        fun apply(ctx: StreamFaultContext, status: ObservationStatus = ObservationStatus.ERROR): ProtectionDecision =
            boundary.noteStreamFault(ctx, status)

        fun acquire(scope: AuthorityScope = health, request: AuthorityRequest = pulse): AuthorityCoordinator.AcquisitionCapability {
            val ticket = checkNotNull(coordinator.issueCheck(scope).value)
            assertEquals(AuthorityOutcome.ACCEPTED, coordinator.complete(ticket, TrustedCheckResult.GRANTED).outcome)
            return checkNotNull(coordinator.acquire(scope, request).value)
        }

        fun open(cap: AuthorityCoordinator.AcquisitionCapability): ProtectedReceipt {
            val decision = boundary.begin(cap, cap.scope, cap.request)
            assertEquals(ProtectionOutcome.ACCEPTED, decision.outcome, decision.issue?.name)
            return assertNotNull(decision.receipt)
        }

        fun accept(
            receipt: ProtectedReceipt,
            value: Double,
            rev: Long = 1,
            at: Instant = REF,
            unit: String = "1",
        ): ProtectionDecision = boundary.accept(receipt, observation(value, unit), rev, at, ResultProvenance.CURRENT)

        fun read(at: Instant = REF, scope: AuthorityScope = health, request: AuthorityRequest = pulse): ProtectionDecision =
            boundary.read(scope, request, at)

        fun publish(
            cap: AuthorityCoordinator.AcquisitionCapability,
            value: Double,
            rev: Long = 1,
            at: Instant = REF,
        ): ProtectedRecord {
            val result = accept(open(cap), value, rev, at)
            assertEquals(ProtectionOutcome.ACCEPTED, result.outcome, result.issue?.name)
            return assertNotNull(read(at, cap.scope, cap.request).record)
        }
    }

    private companion object {
        val REF: Instant = Instant.parse("2026-11-28T00:10:00Z")
        val MID: Instant = Instant.parse("2026-11-28T01:00:00Z")
        val EXPIRES: Instant = Instant.parse("2026-11-28T02:00:00Z")

        fun scope(name: String): AuthorityScope =
            (AuthorityScope.parse("test-authority", "test-principal", name) as DomainParse.Accepted).value

        fun request(name: String): AuthorityRequest = (AuthorityRequest.parse(name) as DomainParse.Accepted).value

        fun observation(value: Double, unit: String): Observation<Double> = Observation(
            value, unit, (SourceId.parse("test-source") as DomainParse.Accepted).value,
            Instant.parse("2026-11-28T00:00:00Z"),
            Instant.parse("2026-11-28T00:00:01Z"),
            EXPIRES, ObservationStatus.VALID, ObservationKind.OBSERVED,
        )
    }
}
