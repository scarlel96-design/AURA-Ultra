package io.github.scarlel96.aura.seam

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
import io.github.scarlel96.aura.intelligence.IntelligenceSample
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
        assertEquals(12.0, seam.publishedPayload(published)?.value)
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
        assertNull(seam.publishedPayload(decision))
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
        assertNull(seam.publishedPayload(disconnected))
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
        assertNull(seam.publishedPayload(older))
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
        assertNull(seam.publishedPayload(expired))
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
        assertNull(restarted.publishedPayload(refresh(restarted)))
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
            sample = IntelligenceSample(referenceTime = reference(), batteryPercent = observed(80.0)),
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
    fun sourceScanRejectsPlatformAndReimplementedProtection() {
        val sources = Path.of(System.getProperty("aura.seam.sources"))
        val text = Files.walk(sources).asSequence()
            .filter { it.isRegularFile() && it.toString().endsWith(".kt") }
            .sorted()
            .joinToString("\n") { it.readText() }
        assertEquals(emptyList(), seamViolations(text))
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

    private fun observed(
        value: Double?,
        status: ObservationStatus = ObservationStatus.VALID,
        kind: ObservationKind = ObservationKind.OBSERVED,
    ): Observation<Double> {
        return Observation(
            value = value,
            unit = "1",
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
