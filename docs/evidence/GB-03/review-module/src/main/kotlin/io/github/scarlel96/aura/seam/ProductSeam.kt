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
import io.github.scarlel96.aura.intelligence.StreamFaultContext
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
    /**
     * 권한 확인을 요청하는 시점이다. 반환된 CheckTicket만 나중에 completeCheck에 넘긴다.
     * 지연된 응답으로 이 메서드를 다시 호출하면 새 권한이 생긴다.
     */
    fun beginCheck(scope: AuthorityScope): AuthorityDecision<AuthorityCoordinator.CheckTicket> {
        return coordinator.issueCheck(scope)
    }

    /** 요청 시점에 받은 티켓만 완료한다. 철회, 재부여, 다른 세션의 티켓에 권한을 새로 부여하지 않는다. */
    fun completeCheck(
        ticket: AuthorityCoordinator.CheckTicket,
        result: TrustedCheckResult,
    ): AuthorityDecision<*> = coordinator.complete(ticket, result)

    /**
     * 확인 요청과 결과가 같은 호출에 있을 때만 쓴다.
     * 비동기 콜백은 beginCheck가 돌려준 티켓으로 completeCheck를 호출한다.
     */
    fun onTrustedPlatformCheck(
        scope: AuthorityScope,
        result: TrustedCheckResult,
    ): AuthorityDecision<*> {
        val issued = beginCheck(scope)
        val ticket = issued.value ?: return issued
        return completeCheck(ticket, result)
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
     * 수집을 시작하는 시점이다. capability와 receipt는 이 호출에서만 발급한다.
     * faultContext는 이 시점의 경계다. 완료 콜백이 새로 만들지 않는다.
     */
    fun beginAcquisition(scope: AuthorityScope, request: AuthorityRequest): SeamSubmit {
        if (!bindings.contains(scope to request)) {
            return SeamSubmit.Refused(RefuseReason.UNBOUND_STREAM)
        }
        val faultContext = boundary.captureStreamFaultContext(scope, request)
        val capability = coordinator.acquire(scope, request).value
            ?: return SeamSubmit.Refused(RefuseReason.MISSING_CAPABILITY)
        return SeamSubmit.Started(boundary.begin(capability, scope, request), faultContext)
    }

    /**
     * 시작 시점에 받은 receipt와 faultContext만 완료한다.
     * 관측이 늦게 도착해도 acquire나 issueCheck를 다시 호출하지 않는다.
     */
    fun completeAcquisition(
        started: SeamSubmit.Started,
        observation: Observation<*>,
        dataRevision: Long,
        referenceTime: Instant,
        provenance: ResultProvenance,
    ): SeamSubmit {
        val receipt = started.decision.receipt ?: return SeamSubmit.Boundary(started.decision)
        if (!bindings.contains(receipt.scope to receipt.request)) {
            return SeamSubmit.Refused(RefuseReason.UNBOUND_STREAM)
        }
        if (provenance != ResultProvenance.CURRENT) {
            return SeamSubmit.Refused(RefuseReason.NON_CURRENT_PROVENANCE)
        }
        when (observation.status) {
            ObservationStatus.DENIED -> {
                boundary.invalidate(receipt.scope)
                return SeamSubmit.Boundary(boundary.read(receipt.scope, receipt.request, referenceTime))
            }
            ObservationStatus.ERROR -> {
                return SeamSubmit.Boundary(boundary.noteStreamFault(started.faultContext, ObservationStatus.ERROR))
            }
            ObservationStatus.UNAVAILABLE -> {
                return SeamSubmit.Boundary(
                    boundary.noteStreamFault(started.faultContext, ObservationStatus.UNAVAILABLE),
                )
            }
            ObservationStatus.VALID -> {
                if (observation.kind != ObservationKind.OBSERVED) {
                    return SeamSubmit.Refused(RefuseReason.STATUS_NOT_ACCEPTABLE)
                }
            }
            ObservationStatus.STALE -> return SeamSubmit.Refused(RefuseReason.STATUS_NOT_ACCEPTABLE)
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
        return SeamSubmit.Boundary(boundary.read(receipt.scope, receipt.request, referenceTime))
    }

    /**
     * 현재 관측만 보호 경계에 전달한다.
     * 이 호출은 요청과 완료가 같은 순간인 동기 경로다. 지연된 콜백은 beginAcquisition의 receipt를 넘긴다.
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

    /**
     * 현재 보호 경계를 다시 읽고, 그 결과가 넘긴 결정과 같은 공개 기록일 때만 값을 반환한다.
     * 이전 객체, 다른 세션, 만료, 이전 revision은 null이다.
     * 이미 호출자가 복사해 간 값을 지우지는 않는다.
     */
    fun publishedPayload(decision: ProtectionDecision, referenceTime: Instant): Observation<*>? {
        val held = decision.record ?: return null
        if (decision.outcome != ProtectionOutcome.PUBLISHED) {
            return null
        }
        if (!bindings.contains(held.scope to held.request)) {
            return null
        }
        val current = boundary.read(held.scope, held.request, referenceTime)
        val live = current.record
        if (current.outcome != ProtectionOutcome.PUBLISHED || live == null || live !== held) {
            return null
        }
        if (live.scope != held.scope ||
            live.request != held.request ||
            live.order != held.order ||
            live.generation != held.generation ||
            live.acquisitionId != held.acquisitionId ||
            live.dataRevision != held.dataRevision
        ) {
            return null
        }
        return live.payload()
    }

    /**
     * 공개 표시 입력만 받는다. 배터리, 강수, 건강 관측을 이 경로로 넣지 않는다.
     * deliveredIntent가 null이면 숫자와 모션 완화를 공개하지 않는다.
     * 플랫폼 시계는 이 모듈이 끄지 않는다.
     */
    fun stepPublic(
        previous: MachineState?,
        referenceTime: Instant,
        motionReduction: Boolean = false,
        ambientDisplay: Boolean = false,
        lastDeliverySequence: Long = 0L,
        lastDeliveryEpoch: Long = 0L,
        openDeliverySession: Boolean = false,
    ): DisplayRelease {
        return releaseStep(
            previous,
            IntelligenceSample(
                referenceTime = referenceTime,
                motionReduction = motionReduction,
                ambientDisplay = ambientDisplay,
            ),
            lastDeliverySequence,
            lastDeliveryEpoch,
            openDeliverySession,
        )
    }

    /**
     * 보호 숫자는 현재 publishedPayload가 반환한 스칼라만 표시 샘플에 복사한다.
     * 결정 객체와 보호 원본 관측은 DisplayRelease에 넣지 않는다.
     */
    fun stepProtected(
        previous: MachineState?,
        referenceTime: Instant,
        battery: ProtectionDecision? = null,
        precipitation: ProtectionDecision? = null,
        motionReduction: Boolean = false,
        ambientDisplay: Boolean = false,
        lastDeliverySequence: Long = 0L,
        lastDeliveryEpoch: Long = 0L,
        openDeliverySession: Boolean = false,
    ): DisplayRelease {
        val batteryReading = protectedReading(battery, referenceTime)
        val precipitationReading = protectedReading(precipitation, referenceTime)
        return releaseStep(
            previous,
            IntelligenceSample(
                referenceTime = referenceTime,
                batteryPercent = batteryReading?.observation,
                precipitationProbability = precipitationReading?.observation,
                motionReduction = motionReduction,
                ambientDisplay = ambientDisplay,
                batteryRevision = batteryReading?.revision,
                precipitationRevision = precipitationReading?.revision,
            ),
            lastDeliverySequence,
            lastDeliveryEpoch,
            openDeliverySession,
        )
    }

    /** 개별 요청의 오류를 관측한 시점의 경계만 잡아 둔다. 이 호출은 공개 값을 지우지 않는다. */
    fun observeStreamFault(scope: AuthorityScope, request: AuthorityRequest): StreamFaultCapture {
        if (!bindings.contains(scope to request)) {
            return StreamFaultCapture.Refused(RefuseReason.UNBOUND_STREAM)
        }
        return StreamFaultCapture.Captured(boundary.captureStreamFaultContext(scope, request))
    }

    /** 시작 또는 관측 시점에 받은 컨텍스트만 적용한다. 지금 캡처한 경계로 바꾸지 않는다. */
    fun reportStreamFault(context: StreamFaultContext, status: ObservationStatus): SeamSubmit {
        return SeamSubmit.Boundary(boundary.noteStreamFault(context, status))
    }

    private fun protectedReading(
        decision: ProtectionDecision?,
        referenceTime: Instant,
    ): ProtectedReading? {
        if (decision == null) {
            return null
        }
        val payload = publishedPayload(decision, referenceTime) ?: return null
        val value = payload.value as? Double ?: return null
        @Suppress("UNCHECKED_CAST")
        val observation = payload as Observation<Double>
        if (observation.value != value) {
            return null
        }
        return ProtectedReading(observation, decision.record?.dataRevision)
    }

    private fun releaseStep(
        previous: MachineState?,
        sample: IntelligenceSample,
        lastDeliverySequence: Long,
        lastDeliveryEpoch: Long,
        openDeliverySession: Boolean,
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
    data class Started(
        val decision: ProtectionDecision,
        val faultContext: StreamFaultContext,
    ) : SeamSubmit()
}

sealed class StreamFaultCapture {
    data class Captured(val context: StreamFaultContext) : StreamFaultCapture()
    data class Refused(val reason: RefuseReason) : StreamFaultCapture()
}

private data class ProtectedReading(
    val observation: Observation<Double>,
    val revision: Long?,
)

enum class RefuseReason {
    UNBOUND_STREAM,
    NON_CURRENT_PROVENANCE,
    STATUS_NOT_ACCEPTABLE,
    MISSING_CAPABILITY,
}

/**
 * 화면이 읽는 스칼라다. 보호 결정, 보호 기록, 원본 관측은 넣지 않는다.
 * result는 다음 step의 previous로만 쓴다. 이미 복사된 숫자를 이 객체가 지우지는 않는다.
 */
data class DisplayRelease(
    val result: StepResult,
    val batteryPercent: Double?,
    val precipitationPercent: Double?,
    val motionAllowed: Boolean?,
    val graphicsPowerLimited: Boolean?,
    val suppressPlatformClock: Boolean,
)
