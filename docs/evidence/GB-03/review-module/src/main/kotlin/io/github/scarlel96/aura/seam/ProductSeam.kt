package io.github.scarlel96.aura.seam

import io.github.scarlel96.aura.domain.AuthorityCoordinator
import io.github.scarlel96.aura.domain.AuthorityDecision
import io.github.scarlel96.aura.domain.AuthorityRequest
import io.github.scarlel96.aura.domain.AuthorityScope
import io.github.scarlel96.aura.domain.AuthoritySession
import io.github.scarlel96.aura.domain.DomainParse
import io.github.scarlel96.aura.domain.Observation
import io.github.scarlel96.aura.domain.ObservationKind
import io.github.scarlel96.aura.domain.ObservationStatus
import io.github.scarlel96.aura.domain.TrustedCheckResult
import io.github.scarlel96.aura.intelligence.IntelligenceSample
import io.github.scarlel96.aura.intelligence.MachineState
import io.github.scarlel96.aura.intelligence.PolicyCandidates
import io.github.scarlel96.aura.intelligence.ProtectionDecision
import io.github.scarlel96.aura.intelligence.ProtectionOutcome
import io.github.scarlel96.aura.intelligence.ProtectedBoundary
import io.github.scarlel96.aura.intelligence.ResultProvenance
import io.github.scarlel96.aura.intelligence.StepResult
import io.github.scarlel96.aura.intelligence.deliveredIntent
import io.github.scarlel96.aura.intelligence.step
import java.time.Instant

/**
 * 제품 어댑터가 Domain 권한 계약과 Intelligence 보호 경계를 호출하는 직렬 입구다.
 * 신선도, revision, 권한, 철회는 기존 구현이 판정한다. 이 클래스는 그 판정을 다시 계산하지 않는다.
 * 프로세스 밖 저장, Data Layer, Android SDK, WFF 패키지에 값을 넣지 않는다.
 * 호출자는 이 객체의 메서드를 한 스레드에서 순서대로 호출한다.
 */
class ProductSeam private constructor(
    private val coordinator: AuthorityCoordinator,
    private val boundary: ProtectedBoundary,
    private val bindings: Set<Pair<AuthorityScope, AuthorityRequest>>,
    val policy: PolicyCandidates,
) {
    fun onTrustedPlatformCheck(
        scope: AuthorityScope,
        result: TrustedCheckResult,
    ): AuthorityDecision<*> {
        val issued = coordinator.issueCheck(scope)
        val ticket = issued.value ?: return issued
        return coordinator.complete(ticket, result)
    }

    fun onRevoked(scope: AuthorityScope): AuthorityDecision<*> = boundary.invalidate(scope)

    fun onDisconnected(scope: AuthorityScope, request: AuthorityRequest): SeamSubmit {
        return fault(scope, request, ObservationStatus.ERROR)
    }

    fun onMissing(scope: AuthorityScope, request: AuthorityRequest): SeamSubmit {
        return fault(scope, request, ObservationStatus.UNAVAILABLE)
    }

    fun refresh(
        scope: AuthorityScope,
        request: AuthorityRequest,
        referenceTime: Instant,
    ): SeamSubmit {
        if (!bindings.contains(scope to request)) {
            return SeamSubmit.Refused(RefuseReason.UNBOUND_STREAM)
        }
        return SeamSubmit.Boundary(boundary.read(scope, request, referenceTime))
    }

    /**
     * 현재 관측만 보호 경계에 전달한다.
     * DENIED는 범위 철회, ERROR와 UNAVAILABLE은 해당 스트림 결함이다.
     * 이력, 예측, 추정, 시스템 값과 이미 STALE인 입력은 accept로 보내지 않는다.
     */
    fun submitCurrent(
        scope: AuthorityScope,
        request: AuthorityRequest,
        observation: Observation<*>,
        dataRevision: Long,
        referenceTime: Instant,
        provenance: ResultProvenance,
    ): SeamSubmit {
        if (!bindings.contains(scope to request)) {
            return SeamSubmit.Refused(RefuseReason.UNBOUND_STREAM)
        }
        if (provenance != ResultProvenance.CURRENT) {
            return SeamSubmit.Refused(RefuseReason.NON_CURRENT_PROVENANCE)
        }
        when (observation.status) {
            ObservationStatus.DENIED -> {
                boundary.invalidate(scope)
                return SeamSubmit.Boundary(boundary.read(scope, request, referenceTime))
            }
            ObservationStatus.ERROR -> return fault(scope, request, ObservationStatus.ERROR)
            ObservationStatus.UNAVAILABLE -> return fault(scope, request, ObservationStatus.UNAVAILABLE)
            ObservationStatus.VALID -> {
                if (observation.kind != ObservationKind.OBSERVED) {
                    return SeamSubmit.Refused(RefuseReason.STATUS_NOT_ACCEPTABLE)
                }
            }
            ObservationStatus.STALE -> return SeamSubmit.Refused(RefuseReason.STATUS_NOT_ACCEPTABLE)
        }
        val capability = coordinator.acquire(scope, request).value
            ?: return SeamSubmit.Refused(RefuseReason.MISSING_CAPABILITY)
        val started = boundary.begin(capability, scope, request)
        val receipt = started.receipt
        if (started.outcome != ProtectionOutcome.ACCEPTED || receipt == null) {
            return SeamSubmit.Boundary(started)
        }
        val accepted = boundary.accept(
            receipt,
            observation,
            dataRevision,
            referenceTime,
            ResultProvenance.CURRENT,
        )
        if (accepted.outcome != ProtectionOutcome.ACCEPTED) {
            return SeamSubmit.Boundary(accepted)
        }
        return SeamSubmit.Boundary(boundary.read(scope, request, referenceTime))
    }

    /** PUBLISHED 기록의 값만 반환한다. 철회, 거절, 부재는 null이며 0으로 바꾸지 않는다. */
    fun publishedPayload(decision: ProtectionDecision): Observation<*>? {
        if (decision.outcome != ProtectionOutcome.PUBLISHED) {
            return null
        }
        return decision.record?.payload()
    }

    /**
     * 기존 step 결과에 표시 공개를 씌운다.
     * deliveredIntent가 null이면 숫자와 모션 완화를 공개하지 않는다.
     * 플랫폼 시계는 이 모듈이 끄지 않는다.
     */
    fun stepPublic(
        previous: MachineState?,
        sample: IntelligenceSample,
        lastDeliverySequence: Long = 0L,
        lastDeliveryEpoch: Long = 0L,
        openDeliverySession: Boolean = false,
    ): DisplayRelease {
        val result = step(
            previous,
            sample,
            policy,
            lastDeliverySequence,
            lastDeliveryEpoch,
            openDeliverySession,
        )
        val intent = result.deliveredIntent()
        return if (intent == null) {
            DisplayRelease(
                result = result,
                batteryPercent = null,
                precipitationPercent = null,
                motionAllowed = null,
                graphicsPowerLimited = null,
                suppressPlatformClock = false,
            )
        } else {
            DisplayRelease(
                result = result,
                batteryPercent = intent.publishedBatteryPercent,
                precipitationPercent = intent.publishedPrecipitation,
                motionAllowed = intent.motionAllowed,
                graphicsPowerLimited = intent.graphicsPowerLimited,
                suppressPlatformClock = false,
            )
        }
    }

    private fun fault(
        scope: AuthorityScope,
        request: AuthorityRequest,
        status: ObservationStatus,
    ): SeamSubmit {
        if (!bindings.contains(scope to request)) {
            return SeamSubmit.Refused(RefuseReason.UNBOUND_STREAM)
        }
        val context = boundary.captureStreamFaultContext(scope, request)
        return SeamSubmit.Boundary(boundary.noteStreamFault(context, status))
    }

    companion object {
        fun open(
            session: AuthoritySession,
            bindings: List<SeamBinding>,
            monotonicMillis: () -> Long,
            receiptLifetimeMs: Long,
            policy: PolicyCandidates,
        ): ProductSeam {
            require(bindings.isNotEmpty())
            require(receiptLifetimeMs > 0L)
            val pairs = bindings.map { it.scope to it.request }
            require(pairs.size == pairs.toSet().size)
            val coordinator = AuthorityCoordinator.open(session)
            val boundary = ProtectedBoundary(
                coordinator,
                pairs,
                monotonicMillis,
                receiptLifetimeMs,
            )
            return ProductSeam(coordinator, boundary, pairs.toSet(), policy)
        }

        /** 이전 공개 값을 받지 않는다. 재시작 후 보호 스트림은 비어 있다. */
        fun restart(
            session: AuthoritySession,
            bindings: List<SeamBinding>,
            monotonicMillis: () -> Long,
            receiptLifetimeMs: Long,
            policy: PolicyCandidates,
        ): ProductSeam = open(session, bindings, monotonicMillis, receiptLifetimeMs, policy)

        fun openTrusted(
            sessionToken: String,
            bindings: List<BindingTokens>,
            monotonicMillis: () -> Long,
            receiptLifetimeMs: Long,
            policy: PolicyCandidates,
        ): DomainParse<ProductSeam> {
            val session = when (val parsed = AuthoritySession.parse(sessionToken)) {
                is DomainParse.Rejected -> return parsed
                is DomainParse.Accepted -> parsed.value
            }
            val resolved = ArrayList<SeamBinding>(bindings.size)
            for (token in bindings) {
                val scope = when (
                    val parsed = AuthorityScope.parse(token.authority, token.principal, token.category)
                ) {
                    is DomainParse.Rejected -> return parsed
                    is DomainParse.Accepted -> parsed.value
                }
                val request = when (val parsed = AuthorityRequest.parse(token.stream)) {
                    is DomainParse.Rejected -> return parsed
                    is DomainParse.Accepted -> parsed.value
                }
                resolved += SeamBinding(scope, request)
            }
            return DomainParse.Accepted(
                open(session, resolved, monotonicMillis, receiptLifetimeMs, policy),
            )
        }
    }
}

data class SeamBinding(
    val scope: AuthorityScope,
    val request: AuthorityRequest,
)

data class BindingTokens(
    val authority: String,
    val principal: String,
    val category: String,
    val stream: String,
)

sealed class SeamSubmit {
    data class Boundary(val decision: ProtectionDecision) : SeamSubmit()
    data class Refused(val reason: RefuseReason) : SeamSubmit()
}

enum class RefuseReason {
    UNBOUND_STREAM,
    NON_CURRENT_PROVENANCE,
    STATUS_NOT_ACCEPTABLE,
    MISSING_CAPABILITY,
}

data class DisplayRelease(
    val result: StepResult,
    val batteryPercent: Double?,
    val precipitationPercent: Double?,
    val motionAllowed: Boolean?,
    val graphicsPowerLimited: Boolean?,
    val suppressPlatformClock: Boolean,
)
