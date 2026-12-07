package io.github.scarlel96.aura.seam

import io.github.scarlel96.aura.domain.AuthorityCoordinator
import io.github.scarlel96.aura.domain.AuthorityIssue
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
import io.github.scarlel96.aura.intelligence.PolicyCandidates
import io.github.scarlel96.aura.intelligence.ProtectionIssue
import io.github.scarlel96.aura.intelligence.ProtectionOutcome
import io.github.scarlel96.aura.intelligence.ResultProvenance
import io.github.scarlel96.aura.intelligence.StepResult
import io.github.scarlel96.aura.intelligence.WithdrawalReason
import java.nio.file.Files
import java.nio.file.Path
import java.time.Instant
import kotlin.io.path.isRegularFile
import kotlin.io.path.readText
import kotlin.streams.asSequence
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertIs
import kotlin.test.assertNull
import kotlin.test.assertTrue

class ProductSeamTest {
    private val clock = ManualClock()
    private val policy = PolicyCandidates.documented()

    @Test
    fun currentReadingPublishesOnlyThroughTheBoundary() {
        val seam = seam()
        grant(seam)
        val published = submit(seam, observed(12.0), 1L)
        assertEquals(ProtectionOutcome.PUBLISHED, published.outcome)
        assertEquals(12.0, seam.publishedPayload(published, reference())?.value)
        assertEquals(12.0, refresh(seam).record?.payload()?.value)
    }

    @Test
    fun revocationClearsTheScopeAndLeavesTheSibling() {
        val seam = seam(health to pulse, steps to gait)
        grant(seam, health)
        grant(seam, steps)
        submit(seam, observed(4.0), 1L, health, pulse)
        submit(seam, observed(9.0), 1L, steps, gait)
        val denied = seam.submitCurrent(
            health,
            pulse,
            observed(null, ObservationStatus.DENIED),
            2L,
            reference(),
            ResultProvenance.CURRENT,
        )
        val decision = boundary(denied)
        assertEquals(ProtectionOutcome.WITHDRAWN, decision.outcome)
        assertEquals(WithdrawalReason.AUTHORITY_INVALIDATED, decision.withdrawal?.reason)
        assertNull(seam.publishedPayload(decision, reference()))
        assertNull(refresh(seam, health, pulse).record)
        assertEquals(9.0, refresh(seam, steps, gait).record?.payload()?.value)
    }

    @Test
    fun missingAndDisconnectWithdrawOneStreamWithoutAZero() {
        val seam = seam(health to pulse, health to gait)
        grant(seam, health)
        submit(seam, observed(1.0), 1L, health, pulse)
        submit(seam, observed(2.0), 1L, health, gait)
        val missing = boundary(seam.onMissing(health, pulse))
        assertEquals(WithdrawalReason.STREAM_UNAVAILABLE, missing.withdrawal?.reason)
        assertNull(missing.record?.payload()?.value)
        assertEquals(2.0, refresh(seam, health, gait).record?.payload()?.value)
        val disconnected = boundary(seam.onDisconnected(health, gait))
        assertEquals(WithdrawalReason.STREAM_ERROR, disconnected.withdrawal?.reason)
        assertNull(seam.publishedPayload(disconnected, reference()))
        assertNull(refresh(seam, health, gait).record)
    }

    @Test
    fun duplicateAndOlderRevisionDoNotReplaceThePublishedValue() {
        val seam = seam()
        grant(seam)
        submit(seam, observed(4.0), 2L)
        val duplicate = boundary(submitRaw(seam, observed(4.0), 2L))
        assertEquals(ProtectionIssue.SUPERSEDED, duplicate.issue)
        assertEquals(4.0, refresh(seam).record?.payload()?.value)
        val older = boundary(submitRaw(seam, observed(1.0), 1L))
        assertEquals(ProtectionIssue.SUPERSEDED, older.issue)
        assertEquals(4.0, refresh(seam).record?.payload()?.value)
        assertNull(seam.publishedPayload(older, reference()))
    }

    @Test
    fun expiredInputIsNotPublishedAsANumber() {
        val seam = seam()
        grant(seam)
        val expired = boundary(
            submitRaw(seam, observed(3.0), 1L, Instant.parse("2026-11-28T02:00:00Z")),
        )
        assertEquals(ProtectionIssue.TTL_SEPARATE, expired.issue)
        assertEquals(ProtectionIssue.ABSENT, refresh(seam).issue)
        assertNull(seam.publishedPayload(expired, reference()))
    }

    @Test
    fun historicalForecastAndUngrantedInputsDoNotPublish() {
        val seam = seam()
        val ungranted = seam.submitCurrent(
            health,
            pulse,
            observed(5.0),
            1L,
            reference(),
            ResultProvenance.CURRENT,
        )
        assertEquals(RefuseReason.MISSING_CAPABILITY, assertIs<SeamSubmit.Refused>(ungranted).reason)
        grant(seam)
        submit(seam, observed(5.0), 1L)
        val historical = seam.submitCurrent(
            health,
            pulse,
            observed(8.0),
            2L,
            reference(),
            ResultProvenance.HISTORICAL,
        )
        assertEquals(RefuseReason.NON_CURRENT_PROVENANCE, assertIs<SeamSubmit.Refused>(historical).reason)
        val forecast = seam.submitCurrent(
            health,
            pulse,
            observed(8.0, kind = ObservationKind.FORECAST),
            2L,
            reference(),
            ResultProvenance.CURRENT,
        )
        assertEquals(RefuseReason.STATUS_NOT_ACCEPTABLE, assertIs<SeamSubmit.Refused>(forecast).reason)
        assertEquals(5.0, refresh(seam).record?.payload()?.value)
    }

    @Test
    fun restartDropsProtectedValues() {
        val seam = seam()
        grant(seam)
        submit(seam, observed(6.0), 1L)
        val restarted = ProductSeam.restart(
            session(),
            listOf(SeamBinding(health, pulse)),
            clock,
            RECEIPT_LIFETIME_MS,
            policy,
        )
        grant(restarted)
        assertEquals(ProtectionIssue.ABSENT, refresh(restarted).issue)
        assertNull(restarted.publishedPayload(refresh(restarted), reference()))
    }

    @Test
    fun rejectedDeliveryDoesNotReleaseNumbersOrThePlatformClock() {
        val seam = seam()
        val broken = policy.copy(powerEnterPercent = 20.0, powerExitPercent = 15.0)
        val release = ProductSeam.open(
            session(),
            listOf(SeamBinding(health, pulse)),
            clock,
            RECEIPT_LIFETIME_MS,
            broken,
        ).stepPublic(
            previous = null,
            referenceTime = reference(),
        )
        assertIs<StepResult.PolicyRejected>(release.result)
        assertNull(release.batteryPercent)
        assertNull(release.precipitationPercent)
        assertNull(release.motionAllowed)
        assertFalse(release.suppressPlatformClock)
    }

    @Test
    fun paddedSessionTokenIsRejectedByTheExistingParser() {
        val parsed = ProductSeam.openTrusted(
            sessionToken = " padded",
            bindings = listOf(BindingTokens("synthetic-authority", "synthetic-principal", "health", "pulse")),
            monotonicMillis = clock,
            receiptLifetimeMs = RECEIPT_LIFETIME_MS,
            policy = policy,
        )
        assertIs<DomainParse.Rejected>(parsed)
    }

    @Test
    fun trustedGrantUsesTheCheckTicketApi() {
        val seam = seam()
        val decision = seam.onTrustedPlatformCheck(health, TrustedCheckResult.GRANTED)
        assertEquals(AuthorityOutcome.ACCEPTED, decision.outcome)
    }

    @Test
    fun heldHandleAfterRevokeDisconnectAndSibling() {
        val seam = seam(health to pulse, steps to gait)
        grant(seam, health)
        grant(seam, steps)
        val pulseDecision = submit(seam, observed(4.0), 1L, health, pulse)
        val gaitDecision = submit(seam, observed(9.0), 1L, steps, gait)
        seam.onRevoked(health)
        assertNull(seam.publishedPayload(pulseDecision, reference()))
        assertEquals(9.0, seam.publishedPayload(gaitDecision, reference())?.value)
        val disconnected = seam()
        grant(disconnected)
        val held = submit(disconnected, observed(12.0), 1L)
        disconnected.onDisconnected(health, pulse)
        assertNull(disconnected.publishedPayload(held, reference()))
        assertNull(refresh(disconnected).record)
    }

    @Test
    fun heldHandleAfterExpiryKeepsTheAlreadyCopiedValue() {
        val seam = seam()
        grant(seam)
        val published = submit(seam, observed(12.0), 1L)
        val copied = seam.publishedPayload(published, reference())?.value
        assertEquals(12.0, copied)
        val later = Instant.parse("2026-11-28T03:00:00Z")
        val refreshed = boundary(seam.refresh(health, pulse, later))
        assertEquals(ProtectionOutcome.WITHDRAWN, refreshed.outcome)
        assertEquals(WithdrawalReason.EXPIRED, refreshed.withdrawal?.reason)
        assertNull(seam.publishedPayload(published, later))
        assertEquals(12.0, copied)
    }

    @Test
    fun heldHandleAfterNewerRevisionRestartAndForeignSeam() {
        val seam = seam()
        grant(seam)
        val first = submit(seam, observed(4.0), 1L)
        val second = submit(seam, observed(9.0), 2L)
        assertNull(seam.publishedPayload(first, reference()))
        assertEquals(9.0, seam.publishedPayload(second, reference())?.value)
        val other = seam()
        grant(other)
        val foreign = submit(other, observed(7.0), 1L)
        assertNull(other.publishedPayload(second, reference()))
        assertNull(seam.publishedPayload(foreign, reference()))
        assertEquals(7.0, other.publishedPayload(foreign, reference())?.value)
        val restarted = restartedSeam()
        assertNull(restarted.publishedPayload(second, reference()))
        assertEquals(ProtectionIssue.ABSENT, refresh(restarted).issue)
    }

    @Test
    fun staleGrantAfterRevokeRegrantAndRestart() {
        val seam = seam()
        val first = ticket(seam.beginCheck(health))
        seam.onRevoked(health)
        val revoked = seam.completeCheck(first, TrustedCheckResult.GRANTED)
        assertEquals(AuthorityOutcome.REJECTED, revoked.outcome)
        assertEquals(AuthorityIssue.STALE_TICKET, revoked.issue)
        assertEquals(AuthorityState.UNKNOWN, revoked.view.state)
        assertEquals(
            RefuseReason.MISSING_CAPABILITY,
            assertIs<SeamSubmit.Refused>(submitRaw(seam, observed(12.0), 1L)).reason,
        )
        val replacement = ticket(seam.beginCheck(health))
        val granted = seam.completeCheck(replacement, TrustedCheckResult.GRANTED)
        assertEquals(AuthorityOutcome.ACCEPTED, granted.outcome)
        val generation = granted.view.generation
        val stale = seam.completeCheck(first, TrustedCheckResult.GRANTED)
        assertEquals(AuthorityOutcome.REJECTED, stale.outcome)
        assertEquals(AuthorityIssue.STALE_TICKET, stale.issue)
        assertEquals(AuthorityState.GRANTED, stale.view.state)
        assertEquals(generation, stale.view.generation)
        val restarted = restartedSeam()
        val foreign = restarted.completeCheck(replacement, TrustedCheckResult.GRANTED)
        assertEquals(AuthorityOutcome.REJECTED, foreign.outcome)
        assertEquals(AuthorityIssue.FOREIGN_ISSUER, foreign.issue)
        assertEquals(AuthorityState.UNKNOWN, foreign.view.state)
    }

    @Test
    fun lateObservationAfterRegrantAndRestart() {
        val seam = seam()
        grant(seam)
        val started = started(seam.beginAcquisition(health, pulse))
        val published = boundary(
            seam.completeAcquisition(started, observed(12.0), 1L, reference(), ResultProvenance.CURRENT),
        )
        assertEquals(ProtectionOutcome.PUBLISHED, published.outcome)
        val lateError = boundary(
            seam.completeAcquisition(
                started,
                observed(null, ObservationStatus.ERROR),
                2L,
                reference(),
                ResultProvenance.CURRENT,
            ),
        )
        assertEquals(ProtectionIssue.STALE_FAULT, lateError.issue)
        assertEquals(12.0, refresh(seam).record?.payload()?.value)

        val revoked = seam()
        grant(revoked)
        val open = started(revoked.beginAcquisition(health, pulse))
        revoked.onRevoked(health)
        val regrant = ticket(revoked.beginCheck(health))
        assertEquals(AuthorityOutcome.ACCEPTED, revoked.completeCheck(regrant, TrustedCheckResult.GRANTED).outcome)
        val late = boundary(
            revoked.completeAcquisition(open, observed(12.0), 1L, reference(), ResultProvenance.CURRENT),
        )
        assertEquals(ProtectionOutcome.REJECTED, late.outcome)
        assertEquals(ProtectionIssue.STALE_RECEIPT, late.issue)
        assertNull(refresh(revoked).record?.payload()?.value)

        val restartedSource = seam()
        grant(restartedSource)
        val previous = started(restartedSource.beginAcquisition(health, pulse))
        val restarted = restartedSeam()
        grant(restarted)
        val foreign = boundary(
            restarted.completeAcquisition(previous, observed(12.0), 1L, reference(), ResultProvenance.CURRENT),
        )
        assertEquals(ProtectionIssue.FOREIGN_RECORD, foreign.issue)
        assertEquals(ProtectionIssue.ABSENT, refresh(restarted).issue)
    }

    @Test
    fun delayedFaultDoesNotClearANewerPublication() {
        val seam = seam(health to pulse, health to gait)
        grant(seam, health)
        val captured = assertIs<StreamFaultCapture.Captured>(seam.observeStreamFault(health, pulse))
        submit(seam, observed(1.0), 1L, health, pulse)
        submit(seam, observed(2.0), 1L, health, gait)
        val noted = boundary(seam.reportStreamFault(captured.context, ObservationStatus.ERROR))
        assertEquals(ProtectionIssue.STALE_FAULT, noted.issue)
        assertEquals(1.0, refresh(seam, health, pulse).record?.payload()?.value)
        assertEquals(2.0, refresh(seam, health, gait).record?.payload()?.value)
        val ignored = boundary(seam.reportStreamFault(captured.context, ObservationStatus.VALID))
        assertEquals(ProtectionIssue.INVALID_OBSERVATION, ignored.issue)
        assertEquals(1.0, refresh(seam, health, pulse).record?.payload()?.value)
    }

    @Test
    fun currentDisconnectDiffersFromAnOldRequestFault() {
        val seam = seam()
        grant(seam)
        submit(seam, observed(3.0), 1L)
        val captured = assertIs<StreamFaultCapture.Captured>(seam.observeStreamFault(health, pulse))
        val newer = submit(seam, observed(4.0), 2L)
        val late = boundary(seam.reportStreamFault(captured.context, ObservationStatus.ERROR))
        assertEquals(ProtectionIssue.STALE_FAULT, late.issue)
        assertEquals(4.0, seam.publishedPayload(newer, reference())?.value)
        val disconnected = boundary(seam.onDisconnected(health, pulse))
        assertEquals(WithdrawalReason.STREAM_ERROR, disconnected.withdrawal?.reason)
        assertNull(seam.publishedPayload(newer, reference()))
        assertNull(refresh(seam).record)
    }

    @Test
    fun publicStepDoesNotIngressProtectedNumbers() {
        val seam = seam()
        grant(seam)
        submit(seam, observed(80.0, unit = "percent"), 1L)
        val release = seam.stepPublic(previous = null, referenceTime = reference())
        assertNull(release.batteryPercent)
        assertNull(release.precipitationPercent)
        assertFalse(release.suppressPlatformClock)
    }

    @Test
    fun protectedStepReleasesOnlyTheCurrentScalar() {
        val seam = seam()
        grant(seam)
        val published = submit(seam, observed(80.0, unit = "percent"), 1L)
        val shown = seam.stepProtected(previous = null, referenceTime = reference(), battery = published)
        assertEquals(80.0, shown.batteryPercent)
        assertNull(shown.precipitationPercent)
        val other = seam()
        grant(other)
        assertNull(other.stepProtected(previous = null, referenceTime = reference(), battery = published).batteryPercent)
        seam.onRevoked(health)
        assertNull(seam.stepProtected(previous = null, referenceTime = reference(), battery = published).batteryPercent)
        val replacement = seam()
        grant(replacement)
        val first = submit(replacement, observed(70.0, unit = "percent"), 1L)
        val second = submit(replacement, observed(65.0, unit = "percent"), 2L)
        assertNull(replacement.stepProtected(previous = null, referenceTime = reference(), battery = first).batteryPercent)
        assertEquals(65.0, replacement.stepProtected(previous = null, referenceTime = reference(), battery = second).batteryPercent)
    }

    @Test
    fun sourceScanRejectsPlatformAndReimplementedProtection() {
        val sources = Path.of(System.getProperty("aura.seam.sources"))
        val text = Files.walk(sources).asSequence()
            .filter { it.isRegularFile() && it.toString().endsWith(".kt") }
            .sorted()
            .joinToString("\n") { it.readText() }
        assertEquals(emptyList(), seamViolations(text))
        val release = text.substringAfter("data class DisplayRelease(").substringBefore("\n)")
        assertFalse(release.contains("Observation"))
        assertFalse(release.contains("ProtectionDecision"))
        assertFalse(release.contains("ProtectedRecord"))
        assertFalse(release.contains("ProtectedReceipt"))
        assertTrue(seamViolations("import android.app.Activity").isNotEmpty())
        assertTrue(seamViolations("deriveStatus(observation, referenceTime)").isNotEmpty())
        assertTrue(seamViolations("chooseOfflineFallback(").isNotEmpty())
        assertTrue(seamViolations("projectFixture(").isNotEmpty())
    }

    private fun seam(vararg binding: Pair<AuthorityScope, AuthorityRequest>): ProductSeam {
        val selected = if (binding.isEmpty()) arrayOf(health to pulse) else binding
        return ProductSeam.open(
            session(),
            selected.map { SeamBinding(it.first, it.second) },
            clock,
            RECEIPT_LIFETIME_MS,
            policy,
        )
    }

    private fun grant(seam: ProductSeam) = grant(seam, health)

    private fun grant(seam: ProductSeam, scope: AuthorityScope) {
        assertEquals(AuthorityOutcome.ACCEPTED, seam.onTrustedPlatformCheck(scope, TrustedCheckResult.GRANTED).outcome)
    }

    private fun submit(
        seam: ProductSeam,
        observation: Observation<Double>,
        revision: Long,
    ) = submit(seam, observation, revision, health, pulse)

    private fun submit(
        seam: ProductSeam,
        observation: Observation<Double>,
        revision: Long,
        scope: AuthorityScope,
        request: AuthorityRequest,
    ) = boundary(submitRaw(seam, observation, revision, scope, request, reference()))

    private fun submitRaw(
        seam: ProductSeam,
        observation: Observation<Double>,
        revision: Long,
    ) = submitRaw(seam, observation, revision, health, pulse, reference())

    private fun submitRaw(
        seam: ProductSeam,
        observation: Observation<Double>,
        revision: Long,
        referenceTime: Instant,
    ) = submitRaw(seam, observation, revision, health, pulse, referenceTime)

    private fun submitRaw(
        seam: ProductSeam,
        observation: Observation<Double>,
        revision: Long,
        scope: AuthorityScope,
        request: AuthorityRequest,
        referenceTime: Instant,
    ): SeamSubmit {
        return seam.submitCurrent(
            scope,
            request,
            observation,
            revision,
            referenceTime,
            ResultProvenance.CURRENT,
        )
    }

    private fun refresh(seam: ProductSeam) = refresh(seam, health, pulse)

    private fun refresh(
        seam: ProductSeam,
        scope: AuthorityScope,
        request: AuthorityRequest,
    ) = boundary(seam.refresh(scope, request, reference()))

    private fun boundary(submit: SeamSubmit) = assertIs<SeamSubmit.Boundary>(submit).decision

    private fun session(): AuthoritySession {
        return (AuthoritySession.parse("gb03-session") as DomainParse.Accepted).value
    }

    private fun restartedSeam(): ProductSeam {
        return ProductSeam.restart(
            session(),
            listOf(SeamBinding(health, pulse)),
            clock,
            RECEIPT_LIFETIME_MS,
            policy,
        )
    }

    private fun ticket(
        decision: io.github.scarlel96.aura.domain.AuthorityDecision<AuthorityCoordinator.CheckTicket>,
    ): AuthorityCoordinator.CheckTicket {
        assertEquals(AuthorityOutcome.ACCEPTED, decision.outcome)
        return checkNotNull(decision.value)
    }

    private fun started(submit: SeamSubmit): SeamSubmit.Started {
        val started = assertIs<SeamSubmit.Started>(submit)
        assertEquals(ProtectionOutcome.ACCEPTED, started.decision.outcome)
        checkNotNull(started.decision.receipt)
        return started
    }

    private fun observed(
        value: Double?,
        status: ObservationStatus = ObservationStatus.VALID,
        kind: ObservationKind = ObservationKind.OBSERVED,
        unit: String = "1",
    ): Observation<Double> {
        return Observation(
            value = value,
            unit = unit,
            source = (SourceId.parse("synthetic-source") as DomainParse.Accepted).value,
            observedAt = Instant.parse("2026-11-28T00:00:00Z"),
            receivedAt = Instant.parse("2026-11-28T00:00:01Z"),
            expiresAt = Instant.parse("2026-11-28T02:00:00Z"),
            status = status,
            kind = kind,
        )
    }

    private fun reference(): Instant = Instant.parse("2026-11-28T00:10:00Z")

    private val health = scope("health")
    private val steps = scope("steps")
    private val pulse = request("pulse")
    private val gait = request("gait")

    private fun scope(category: String): AuthorityScope {
        return (AuthorityScope.parse("synthetic-authority", "synthetic-principal", category) as DomainParse.Accepted).value
    }

    private fun request(stream: String): AuthorityRequest {
        return (AuthorityRequest.parse(stream) as DomainParse.Accepted).value
    }
}

internal fun seamViolations(source: String): List<String> {
    val forbidden = listOf(
        "import android.",
        "import androidx.",
        "deriveStatus(",
        "applyRevision(",
        "validateObservation(",
        "chooseOfflineFallback(",
        "projectFixture(",
        "inspectHealthInput(",
        "System.currentTimeMillis",
        "System.nanoTime",
    )
    return forbidden.filter { source.contains(it) }
}

private class ManualClock(var value: Long = 0L) : () -> Long {
    override fun invoke(): Long = value++
}

private const val RECEIPT_LIFETIME_MS = 10_000L
