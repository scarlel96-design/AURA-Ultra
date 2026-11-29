package io.github.scarlel96.aura.domain

import java.lang.reflect.Modifier
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

class AuthorityAcquisitionFenceTest {
    @Test
    fun firstIssueIsAfterAnEmptyFence() {
        val coordinator = coordinator()
        grant(coordinator, health)
        val empty = fence(coordinator)
        val first = acquire(coordinator)
        assertEquals(1L, first.acquisitionId)
        assertTrue(after(coordinator, first, empty))
    }

    @Test
    fun comparesBeforeEqualAndAfterByIssuanceOrder() {
        val coordinator = coordinator()
        grant(coordinator, health)
        val earlier = acquire(coordinator)
        val equal = acquire(coordinator)
        val edge = fence(coordinator)
        assertFalse(after(coordinator, earlier, edge))
        assertFalse(after(coordinator, equal, edge))
        val later = acquire(coordinator)
        assertEquals(3L, later.acquisitionId)
        assertTrue(after(coordinator, later, edge))
        assertFalse(after(coordinator, later, fence(coordinator)))
    }

    @Test
    fun repeatedReadsPreserveScopeTicketsPermissionsAndNextId() {
        val coordinator = coordinator()
        val consumed = grant(coordinator, health)
        val marker = fence(coordinator)
        val first = acquire(coordinator)
        val sameView = coordinator.view(health)
        repeat(3) {
            assertTrue(after(coordinator, first, marker))
            assertFalse(after(coordinator, first, fence(coordinator)))
        }
        assertEquals(AuthorityOutcome.UNCHANGED, coordinator.complete(consumed, TrustedCheckResult.GRANTED).outcome)
        val pending = assertNotNull(coordinator.issueCheck(health).value)
        repeat(3) {
            assertTrue(after(coordinator, first, marker))
            assertTrue(coordinator.permits(first, health, pulse))
            assertNotNull(coordinator.snapshotAcquisitionFence(health))
        }
        val view = coordinator.view(health)
        assertEquals(sameView.scope, view.scope)
        assertEquals(sameView.state, view.state)
        assertEquals(sameView.generation, view.generation)
        assertEquals(sameView.locked, view.locked)
        assertEquals(2L, pending.number)
        assertEquals(AuthorityOutcome.ACCEPTED, coordinator.complete(pending, TrustedCheckResult.GRANTED).outcome)
        assertTrue(after(coordinator, first, marker))
        assertEquals(3L, assertNotNull(coordinator.issueCheck(health).value).number)
        assertEquals(2L, acquire(coordinator).acquisitionId)
    }

    @Test
    fun twoRequestsShareScopeOrderButCannotBeRetagged() {
        val coordinator = coordinator()
        grant(coordinator, health)
        val first = acquire(coordinator)
        val marker = fence(coordinator)
        val second = acquire(coordinator, request = gait)
        assertEquals(first.acquisitionId + 1, second.acquisitionId)
        assertFalse(after(coordinator, first, marker))
        assertTrue(after(coordinator, second, marker, request = gait))
        assertFalse(after(coordinator, second, marker, request = pulse))
    }

    @Test
    fun aFenceFromAnotherScopeCannotBlessAnAuthenticCapability() {
        val coordinator = coordinator()
        grant(coordinator, health)
        grant(coordinator, steps)
        val healthFence = fence(coordinator)
        val stepsFence = fence(coordinator, steps)
        val localHealth = acquire(coordinator)
        val localSteps = acquire(coordinator, steps)
        assertEquals(localHealth.acquisitionId, localSteps.acquisitionId)
        assertTrue(after(coordinator, localHealth, healthFence))
        assertTrue(after(coordinator, localSteps, stepsFence, steps))
        assertFalse(after(coordinator, localHealth, stepsFence))
        assertFalse(after(coordinator, localSteps, healthFence, steps))
        assertFalse(after(coordinator, localSteps, healthFence))
    }

    @Test
    fun aCoordinatorWithTheSameSessionTextCannotBorrowEitherToken() {
        val coordinator = coordinator()
        val foreign = coordinator()
        grant(coordinator, health)
        grant(foreign, health)
        val marker = fence(coordinator)
        val foreignFence = fence(foreign)
        val localCapability = acquire(coordinator)
        val foreignCapability = acquire(foreign)
        assertEquals(localCapability.acquisitionId, foreignCapability.acquisitionId)
        assertEquals(localCapability.generation, foreignCapability.generation)
        assertTrue(after(coordinator, localCapability, marker))
        assertFalse(after(coordinator, localCapability, foreignFence))
        assertFalse(after(coordinator, foreignCapability, marker))
        assertFalse(after(coordinator, foreignCapability, foreignFence))
    }

    @Test
    fun rejectsForgedCapabilityAndFenceWithoutExposingFenceValues() {
        val coordinator = coordinator()
        grant(coordinator, health)
        val marker = fence(coordinator)
        val real = acquire(coordinator)
        val counterfeitCapability = object : AuthorityCoordinator.AcquisitionCapability {
            override val scope = real.scope
            override val generation = real.generation
            override val request = real.request
            override val acquisitionId = real.acquisitionId
        }
        val counterfeitFence = object : AuthorityCoordinator.AcquisitionFence {}
        assertTrue(after(coordinator, real, marker))
        assertFalse(after(coordinator, counterfeitCapability, marker))
        assertFalse(after(coordinator, real, counterfeitFence))
        val api = AuthorityCoordinator.AcquisitionFence::class.java
        assertTrue(api.isInterface)
        assertTrue(api.declaredConstructors.isEmpty())
        assertTrue(api.declaredMethods.isEmpty())
        assertTrue(Modifier.isPrivate(marker.javaClass.modifiers))
        assertTrue(marker.javaClass.declaredFields.all { Modifier.isPrivate(it.modifiers) && Modifier.isFinal(it.modifiers) })
        assertTrue(marker.javaClass.declaredMethods.none { it.name == "copy" })
    }

    @Test
    fun regrantRejectsTheOldFenceWithoutResettingTheCounter() {
        val coordinator = coordinator()
        grant(coordinator, health)
        val oldFence = fence(coordinator)
        val original = acquire(coordinator)
        assertTrue(after(coordinator, original, oldFence))
        assertEquals(AuthorityOutcome.ACCEPTED, coordinator.invalidate(health).outcome)
        assertNull(coordinator.snapshotAcquisitionFence(health))
        assertFalse(after(coordinator, original, oldFence))
        grant(coordinator, health)
        val currentFence = fence(coordinator)
        val fresh = acquire(coordinator)
        assertEquals(2L, fresh.acquisitionId)
        assertTrue(fresh.generation > original.generation)
        assertTrue(after(coordinator, fresh, currentFence))
        assertFalse(after(coordinator, fresh, oldFence))
        assertFalse(after(coordinator, original, currentFence))
    }

    @Test
    fun missingUnknownAndDeniedScopesDoNotProduceFencesOrNewRecords() {
        val coordinator = coordinator()
        grant(coordinator, health)
        val marker = fence(coordinator)
        val issued = acquire(coordinator)
        assertEquals(1, records(coordinator).size)
        assertNull(coordinator.snapshotAcquisitionFence(steps))
        assertFalse(after(coordinator, issued, marker, steps))
        assertEquals(1, records(coordinator).size)
        val check = assertNotNull(coordinator.issueCheck(steps).value)
        assertEquals(1L, check.number)
        assertEquals(AuthorityState.UNKNOWN, coordinator.view(steps).state)
        assertNull(coordinator.snapshotAcquisitionFence(steps))
        assertEquals(AuthorityOutcome.ACCEPTED, coordinator.complete(check, TrustedCheckResult.DENIED).outcome)
        assertEquals(AuthorityState.DENIED, coordinator.view(steps).state)
        assertNull(coordinator.snapshotAcquisitionFence(steps))
        assertFalse(after(coordinator, issued, marker, steps))
        assertTrue(after(coordinator, issued, marker))
    }

    @Test
    fun lastIdRemainsPermittedUntilExistingOverflowLockButEqualFenceRejectsIt() {
        val coordinator = coordinator()
        grant(coordinator, health)
        grant(coordinator, steps)
        val otherFence = fence(coordinator, steps)
        seedAcquisitionCounterAtLastId(coordinator)
        val before = fence(coordinator)
        val last = acquire(coordinator)
        assertEquals(Long.MAX_VALUE, last.acquisitionId)
        val atMax = fence(coordinator)
        assertTrue(coordinator.permits(last, health, pulse))
        assertTrue(after(coordinator, last, before))
        assertFalse(after(coordinator, last, atMax))
        assertFalse(after(coordinator, last, fence(coordinator)))
        assertFalse(coordinator.view(health).locked)
        val generation = coordinator.view(health).generation
        assertEquals(AuthorityIssue.LOCKED, coordinator.acquire(health, pulse).issue)
        assertTrue(coordinator.view(health).locked)
        assertEquals(generation, coordinator.view(health).generation)
        assertEquals(AuthorityState.UNKNOWN, coordinator.view(health).state)
        assertNull(coordinator.snapshotAcquisitionFence(health))
        assertFalse(after(coordinator, last, before))
        assertEquals(AuthorityIssue.NOT_GRANTED, coordinator.acquire(health, pulse).issue)
        assertTrue(after(coordinator, acquire(coordinator, steps), otherFence, steps))
    }

    @Test
    fun exhaustedCounterDoesNotResetOnRegrant() {
        val coordinator = coordinator()
        grant(coordinator, health)
        seedAcquisitionCounterAtLastId(coordinator)
        val oldFence = fence(coordinator)
        val last = acquire(coordinator)
        assertTrue(after(coordinator, last, oldFence))
        coordinator.invalidate(health)
        grant(coordinator, health)
        val currentFence = fence(coordinator)
        assertFalse(after(coordinator, last, currentFence))
        assertFalse(coordinator.view(health).locked)
        assertEquals(AuthorityIssue.LOCKED, coordinator.acquire(health, pulse).issue)
        assertTrue(coordinator.view(health).locked)
        assertNull(coordinator.snapshotAcquisitionFence(health))
    }

    private val health = scope("health")
    private val steps = scope("steps")
    private val pulse = request("pulse")
    private val gait = request("gait")

    private fun coordinator(): AuthorityCoordinator =
        AuthorityCoordinator.open((AuthoritySession.parse("fence-session") as DomainParse.Accepted).value)

    private fun grant(coordinator: AuthorityCoordinator, scope: AuthorityScope): AuthorityCoordinator.CheckTicket {
        val ticket = assertNotNull(coordinator.issueCheck(scope).value)
        assertEquals(AuthorityOutcome.ACCEPTED, coordinator.complete(ticket, TrustedCheckResult.GRANTED).outcome)
        return ticket
    }

    private fun fence(coordinator: AuthorityCoordinator, scope: AuthorityScope = health) =
        assertNotNull(coordinator.snapshotAcquisitionFence(scope))

    private fun acquire(
        coordinator: AuthorityCoordinator,
        scope: AuthorityScope = health,
        request: AuthorityRequest = pulse,
    ): AuthorityCoordinator.AcquisitionCapability {
        val result = coordinator.acquire(scope, request)
        assertEquals(AuthorityOutcome.ACCEPTED, result.outcome)
        return assertNotNull(result.value)
    }

    private fun after(
        coordinator: AuthorityCoordinator,
        capability: AuthorityCoordinator.AcquisitionCapability,
        fence: AuthorityCoordinator.AcquisitionFence,
        scope: AuthorityScope = health,
        request: AuthorityRequest = pulse,
    ) = coordinator.wasAcquiredAfter(capability, fence, scope, request)

    private fun records(coordinator: AuthorityCoordinator): Map<*, *> =
        AuthorityCoordinator::class.java.getDeclaredField("records").run {
            isAccessible = true
            get(coordinator) as Map<*, *>
        }

    /** Seed only the next acquisition ID. Use a real grant and the public acquisition path. */
    private fun seedAcquisitionCounterAtLastId(coordinator: AuthorityCoordinator) {
        assertEquals(AuthorityState.GRANTED, coordinator.view(health).state)
        val record = assertNotNull(records(coordinator)[health])
        record.javaClass.getDeclaredField("nextAcquisition").run {
            isAccessible = true
            assertEquals(1L, getLong(record))
            setLong(record, Long.MAX_VALUE)
        }
    }

    private fun scope(category: String): AuthorityScope =
        (AuthorityScope.parse("authority", "principal", category) as DomainParse.Accepted).value

    private fun request(stream: String): AuthorityRequest =
        (AuthorityRequest.parse(stream) as DomainParse.Accepted).value
}
