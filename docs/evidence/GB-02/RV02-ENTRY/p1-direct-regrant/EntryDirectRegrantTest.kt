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
import kotlin.test.assertFalse
import kotlin.test.assertNotEquals
import kotlin.test.assertTrue

/**
 * Scratch-only probe. This class is not part of the registered 124 inventory.
 * Acceptance: direct regrant reconciles a stale open receipt and does not let an
 * old published sibling clear a fresh same-scope publication. An unrelated scope stays.
 */
class EntryDirectRegrantTest {
    @Test
    fun freshBeginAfterDirectRegrantWithOldOpenReceipt() {
        val coordinator = coordinator()
        val health = scope("health")
        val steps = scope("steps")
        val pulse = request("pulse")
        val gait = request("gait")
        val boundary = ProtectedBoundary(
            coordinator,
            listOf(health to pulse, health to gait, steps to gait),
        )
        val stepsCapability = grant(coordinator, steps, gait)
        val stepsAccepted = open(boundary, stepsCapability, steps, gait, observed(9.0), 1, reference())
        assertEquals(ProtectionOutcome.ACCEPTED, stepsAccepted.outcome, stepsAccepted.issue?.name)
        assertEquals(9.0, boundary.read(steps, gait, reference()).record?.payload()?.value)
        val gaitCapability = grant(coordinator, health, gait)
        val opened = boundary.begin(gaitCapability, health, gait)
        assertEquals(ProtectionOutcome.ACCEPTED, opened.outcome, opened.issue?.name)
        val invalidated = coordinator.invalidate(health)
        assertEquals(AuthorityOutcome.ACCEPTED, invalidated.outcome)
        assertEquals(AuthorityState.UNKNOWN, coordinator.view(health).state)
        val fresh = grant(coordinator, health, gait)
        assertNotEquals(gaitCapability.generation, fresh.generation)
        assertTrue(coordinator.permits(fresh, health, gait))
        assertFalse(coordinator.permits(gaitCapability, health, gait))
        val restarted = boundary.begin(fresh, health, gait)
        val stepsAfter = boundary.read(steps, gait, reference())
        assertEquals(
            ProtectionOutcome.ACCEPTED,
            restarted.outcome,
            "fresh begin must not stay blocked by the old open receipt; actual=${restarted.outcome} " +
                "issue=${restarted.issue} steps=${stepsAfter.outcome}/${stepsAfter.record?.payload()?.value}/" +
                "${stepsAfter.withdrawal?.reason}",
        )
        assertEquals(9.0, stepsAfter.record?.payload()?.value)
    }

    @Test
    fun oldPublishedSiblingCheckKeepsFreshGeneration() {
        val coordinator = coordinator()
        val health = scope("health")
        val steps = scope("steps")
        val pulse = request("pulse")
        val gait = request("gait")
        val boundary = ProtectedBoundary(
            coordinator,
            listOf(health to pulse, health to gait, steps to gait),
        )
        val pulseCapability = grant(coordinator, health, pulse)
        val stepsCapability = grant(coordinator, steps, gait)
        open(boundary, stepsCapability, steps, gait, observed(9.0), 1, reference())
        assertEquals(9.0, boundary.read(steps, gait, reference()).record?.payload()?.value)
        val old = open(boundary, pulseCapability, health, pulse, observed(8.0), 1, reference())
        assertEquals(ProtectionOutcome.ACCEPTED, old.outcome, old.issue?.name)
        val oldRead = boundary.read(health, pulse, reference())
        assertEquals(ProtectionOutcome.PUBLISHED, oldRead.outcome, oldRead.issue?.name ?: oldRead.withdrawal?.reason?.name)
        val oldRecord = checkNotNull(oldRead.record)
        assertEquals(8.0, oldRecord.payload().value)
        val invalidated = coordinator.invalidate(health)
        assertEquals(AuthorityOutcome.ACCEPTED, invalidated.outcome)
        val freshGait = grant(coordinator, health, gait)
        assertTrue(coordinator.permits(freshGait, health, gait))
        assertFalse(coordinator.permits(pulseCapability, health, pulse))
        val fresh = open(boundary, freshGait, health, gait, observed(3.0), 1, reference())
        assertEquals(ProtectionOutcome.ACCEPTED, fresh.outcome, fresh.issue?.name)
        val publishedGait = boundary.read(health, gait, reference())
        assertEquals(ProtectionOutcome.PUBLISHED, publishedGait.outcome, publishedGait.withdrawal?.reason?.name)
        assertEquals(3.0, publishedGait.record?.payload()?.value)
        val generation = coordinator.view(health).generation
        val staleCheck = boundary.commit(oldRecord, health, pulse, reference())
        val gaitAfter = boundary.read(health, gait, reference())
        val pulseAfter = boundary.read(health, pulse, reference())
        val stepsAfter = boundary.read(steps, gait, reference())
        assertEquals(
            ProtectionOutcome.PUBLISHED,
            gaitAfter.outcome,
            "old published sibling check must not clear the fresh generation; stale=${staleCheck.outcome} " +
                "issue=${staleCheck.issue} reason=${staleCheck.withdrawal?.reason} " +
                "gait=${gaitAfter.outcome}/${gaitAfter.withdrawal?.reason}/${gaitAfter.record?.payload()?.value} " +
                "pulse=${pulseAfter.outcome}/${pulseAfter.withdrawal?.reason}/${pulseAfter.record?.payload()?.value} " +
                "steps=${stepsAfter.outcome}/${stepsAfter.record?.payload()?.value} " +
                "generation=${coordinator.view(health).generation} was=$generation",
        )
        assertEquals(3.0, gaitAfter.record?.payload()?.value)
        assertEquals(9.0, stepsAfter.record?.payload()?.value)
        assertEquals(generation, coordinator.view(health).generation)
    }

    private fun open(
        boundary: ProtectedBoundary,
        capability: AuthorityCoordinator.AcquisitionCapability,
        scope: AuthorityScope,
        request: AuthorityRequest,
        observation: Observation<*>,
        revision: Long,
        time: Instant,
    ): ProtectionDecision {
        val started = boundary.begin(capability, scope, request)
        assertEquals(ProtectionOutcome.ACCEPTED, started.outcome, started.issue?.name)
        return boundary.accept(
            checkNotNull(started.receipt),
            observation,
            revision,
            time,
            ResultProvenance.CURRENT,
        )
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
