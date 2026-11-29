package io.github.scarlel96.aura.intelligence

import io.github.scarlel96.aura.domain.AuthorityCoordinator
import io.github.scarlel96.aura.domain.AuthorityDecision
import io.github.scarlel96.aura.domain.AuthorityScope
import io.github.scarlel96.aura.domain.AuthorityRequest
import io.github.scarlel96.aura.domain.AuthorityState
import io.github.scarlel96.aura.domain.AuthorityView
import io.github.scarlel96.aura.domain.ClassifiedValue
import io.github.scarlel96.aura.domain.DomainParse
import io.github.scarlel96.aura.domain.Freshness
import io.github.scarlel96.aura.domain.Observation
import io.github.scarlel96.aura.domain.ObservationKind
import io.github.scarlel96.aura.domain.ObservationStatus
import io.github.scarlel96.aura.domain.RevisionCursor
import io.github.scarlel96.aura.domain.RevisionOutcome
import io.github.scarlel96.aura.domain.StatusDerivation
import io.github.scarlel96.aura.domain.applyRevision
import io.github.scarlel96.aura.domain.classifiedValue
import io.github.scarlel96.aura.domain.deriveStatus
import io.github.scarlel96.aura.domain.observationKey
import io.github.scarlel96.aura.domain.validateObservation
import java.time.Instant

/**
 * 획득 시작 때 순서와 capability를 묶고, 완료는 한 번만 받는다.
 * 페이로드는 최종 검사를 통과한 공개 기록에서만 나온다.
 * `step`, `MachineState`, 전달 epoch, AOD, 그래픽 제한을 바꾸지 않는다.
 * 직렬화한 기록은 발급 증거가 아니다. 실제 SDK 출처 구분은 어댑터의 몫이다.
 */
class ProtectedBoundary(
    private val coordinator: AuthorityCoordinator,
    bindings: Collection<Pair<AuthorityScope, AuthorityRequest>>,
    private val monotonicMillis: () -> Long,
    private val receiptLifetimeMs: Long,
) {
    private val slots = LinkedHashMap<StreamKey, Slot>()
    private val seal = Any()
    private var lastTick: Long? = null

    init {
        require(receiptLifetimeMs > 0)
        for (binding in bindings) {
            slots.putIfAbsent(StreamKey(binding.first, binding.second), Slot())
        }
    }

    fun begin(
        capability: AuthorityCoordinator.AcquisitionCapability,
        scope: AuthorityScope,
        request: AuthorityRequest,
    ): ProtectionDecision {
        val key = StreamKey(scope, request)
        val slot = slots[key] ?: return reject(ProtectionIssue.UNKNOWN_MAPPING)
        if (!coordinator.permits(capability, scope, request)) {
            return reject(ProtectionIssue.NOT_PERMITTED)
        }
        if (capability.scope != scope || capability.request != request) {
            return reject(ProtectionIssue.RETAG_REJECTED)
        }
        reconcile(slot, key)
        if (capability.acquisitionId <= slot.seenAcquisition) {
            return reject(ProtectionIssue.DUPLICATE_ACQUISITION)
        }
        val fault = slot.fault
        if (fault != null &&
            (fault.fence == null || !coordinator.wasAcquiredAfter(capability, fault.fence, scope, request))
        ) {
            return reject(ProtectionIssue.FAULT_FENCE)
        }
        val tick = readTick() ?: return reject(ProtectionIssue.RECEIPT_CLOCK_INVALID)
        if (tick > Long.MAX_VALUE - receiptLifetimeMs) {
            return reject(ProtectionIssue.RECEIPT_DEADLINE_OVERFLOW)
        }
        if (slot.open?.let { tick >= it.deadline } == true) {
            slot.open = null
        }
        if (slot.pending?.let { tick >= it.deadline } == true) {
            clearSlot(slot, WithdrawalReason.RECEIPT_EXPIRED, key, capability.generation)
        }
        if (slot.open != null || slot.pending != null) {
            return reject(ProtectionIssue.DUPLICATE_ACQUISITION)
        }
        val order = issueOrder(slot) ?: return reject(ProtectionIssue.ORDER_LOCKED)
        slot.generation = capability.generation
        slot.seenAcquisition = capability.acquisitionId
        val open = BoundAcquisition(seal, capability, order, tick + receiptLifetimeMs)
        slot.open = open
        return ProtectionDecision(ProtectionOutcome.ACCEPTED, null, null, null, open)
    }

    fun accept(
        receipt: ProtectedReceipt,
        observation: Observation<*>,
        dataRevision: Long,
        referenceTime: Instant,
        provenance: ResultProvenance?,
    ): ProtectionDecision {
        val bound = receipt as? BoundAcquisition ?: return reject(ProtectionIssue.FOREIGN_RECORD)
        if (bound.seal !== seal) return reject(ProtectionIssue.FOREIGN_RECORD)
        val key = StreamKey(bound.scope, bound.request)
        val slot = slots[key] ?: return reject(ProtectionIssue.UNKNOWN_MAPPING)
        if (slot.open !== bound) {
            return reject(ProtectionIssue.STALE_RECEIPT)
        }
        if (!coordinator.permits(bound.capability, bound.scope, bound.request)) {
            reconcile(slot, key)
            return withdrawn(slot)
        }
        val timeIssue = receiptTimeIssue(bound)
        if (timeIssue != null) {
            slot.open = null
            return reject(timeIssue)
        }
        if (provenance != ResultProvenance.CURRENT) {
            slot.open = null
            return reject(ProtectionIssue.PROVENANCE_REJECTED)
        }
        bound.attempts += 1
        val screened = screen(observation, referenceTime)
        if (screened != null) {
            return retryOrClose(slot, bound, screened)
        }
        val parsedKey = observationKey(observation.source, bound.request.stream)
        if (parsedKey is DomainParse.Rejected) {
            return retryOrClose(slot, bound, ProtectionIssue.INVALID_OBSERVATION)
        }
        val observationKey = (parsedKey as DomainParse.Accepted).value
        val revision = revise(slot, observationKey, dataRevision, observation)
        if (revision != null) {
            if (revision == ProtectionIssue.INVALID_OBSERVATION) return retryOrClose(slot, bound, revision)
            slot.open = null
            return reject(revision)
        }
        if (isRollback(slot, referenceTime)) {
            slot.open = null
            return reject(ProtectionIssue.CLOCK_ROLLBACK)
        }
        bound.observation = observation
        bound.dataRevision = dataRevision
        slot.open = null
        slot.pending = bound
        slot.cursor = revisionCursor(observationKey, dataRevision, observation)
        slot.finalTime = referenceTime
        return ProtectionDecision(ProtectionOutcome.ACCEPTED, null, null, null, bound)
    }

    fun commit(
        receipt: ProtectedReceipt,
        scope: AuthorityScope,
        request: AuthorityRequest,
        referenceTime: Instant,
    ): ProtectionDecision {
        val issuer = when (receipt) {
            is BoundAcquisition -> receipt.seal
            is IssuedRecord -> receipt.seal
            else -> null
        }
        if (issuer !== seal) return reject(ProtectionIssue.FOREIGN_RECORD)
        if (receipt.scope != scope || receipt.request != request) {
            return reject(ProtectionIssue.RETAG_REJECTED)
        }
        val key = StreamKey(scope, request)
        val slot = slots[key] ?: return reject(ProtectionIssue.UNKNOWN_MAPPING)
        if (receipt !== slot.pending && receipt !== slot.published) return reject(ProtectionIssue.STALE_RECEIPT)
        if (receipt === slot.published && slot.pending != null) return reject(ProtectionIssue.STALE_RECEIPT)
        if (reconcile(slot, key)) return withdrawn(slot)
        return when (receipt) {
            is BoundAcquisition -> finish(slot, receipt, key, referenceTime)
            is IssuedRecord -> recheck(slot, receipt, key, referenceTime)
            else -> reject(ProtectionIssue.FOREIGN_RECORD)
        }
    }

    fun read(
        scope: AuthorityScope,
        request: AuthorityRequest,
        referenceTime: Instant,
    ): ProtectionDecision {
        val key = StreamKey(scope, request)
        val slot = slots[key] ?: return reject(ProtectionIssue.UNKNOWN_MAPPING)
        reconcile(slot, key)
        val pending = slot.pending
        if (pending != null) {
            return commit(pending, scope, request, referenceTime)
        }
        val published = slot.published
        if (published != null) {
            return commit(published, scope, request, referenceTime)
        }
        val withdrawal = slot.withdrawal
        if (withdrawal != null) {
            return ProtectionDecision(ProtectionOutcome.WITHDRAWN, null, null, withdrawal)
        }
        return reject(ProtectionIssue.ABSENT)
    }

    fun invalidate(scope: AuthorityScope): AuthorityDecision<AuthorityView> {
        val decision = coordinator.invalidate(scope)
        for ((key, slot) in slots) {
            if (key.scope == scope) {
                clearSlot(slot, WithdrawalReason.AUTHORITY_INVALIDATED, key, decision.view.generation)
                slot.faultContext = null
            }
        }
        return decision
    }

    fun cancel(receipt: ProtectedReceipt): ProtectionDecision {
        val bound = receipt as? BoundAcquisition ?: return reject(ProtectionIssue.FOREIGN_RECORD)
        if (bound.seal !== seal) return reject(ProtectionIssue.FOREIGN_RECORD)
        val key = StreamKey(bound.scope, bound.request)
        val slot = slots[key] ?: return reject(ProtectionIssue.UNKNOWN_MAPPING)
        if (bound !== slot.open && bound !== slot.pending) return reject(ProtectionIssue.STALE_RECEIPT)
        if (reconcile(slot, key)) return withdrawn(slot)
        val timeIssue = receiptTimeIssue(bound)
        if (bound === slot.open) {
            slot.open = null
            return reject(timeIssue ?: ProtectionIssue.RECEIPT_CANCELLED)
        }
        clearSlot(slot, timeIssue?.let(::receiptWithdrawal) ?: WithdrawalReason.RECEIPT_CANCELLED, key, bound.generation)
        return withdrawn(slot)
    }

    /** Capture the issuance fence when the trusted serial caller observes the fault. */
    fun captureStreamFaultContext(scope: AuthorityScope, request: AuthorityRequest): StreamFaultContext {
        val key = StreamKey(scope, request)
        val view = coordinator.view(scope)
        val slot = slots[key]
        val context = IssuedFaultContext(
            seal, key, view.generation, view.state, view.locked,
            if (slot != null) coordinator.snapshotAcquisitionFence(scope) else null,
            slot?.let(::lastIssuedOrder) ?: 0L,
        )
        slot?.faultContext = context
        return context
    }

    fun noteStreamFault(context: StreamFaultContext, status: ObservationStatus): ProtectionDecision {
        val reason = when (status) {
            ObservationStatus.ERROR -> WithdrawalReason.STREAM_ERROR
            ObservationStatus.UNAVAILABLE -> WithdrawalReason.STREAM_UNAVAILABLE
            else -> return reject(ProtectionIssue.INVALID_OBSERVATION)
        }
        val issued = context as? IssuedFaultContext ?: return reject(ProtectionIssue.FOREIGN_FAULT)
        if (issued.seal !== seal) return reject(ProtectionIssue.FOREIGN_FAULT)
        val key = issued.key
        val slot = slots[key] ?: return reject(ProtectionIssue.UNKNOWN_MAPPING)
        val view = coordinator.view(key.scope)
        if (slot.faultContext !== issued || issued.generation != view.generation ||
            issued.state != view.state || issued.locked != view.locked
        ) {
            return reject(ProtectionIssue.STALE_FAULT)
        }
        reconcile(slot, key, view)
        slot.faultContext = null
        return applyStreamFault(slot, issued, reason)
    }

    private fun applyStreamFault(slot: Slot, fault: IssuedFaultContext, reason: WithdrawalReason): ProtectionDecision {
        val published = slot.published
        if (published != null && wasAcquiredAfter(fault, published.capability)) {
            return reject(ProtectionIssue.STALE_FAULT)
        }
        val open = slot.open
        val pending = slot.pending
        val keepOpen = open?.takeIf { wasAcquiredAfter(fault, it.capability) }
        val keepPending = pending?.takeIf { wasAcquiredAfter(fault, it.capability) }
        val order = maxOf(
            fault.order,
            published?.order ?: 0L,
            open?.takeIf { it !== keepOpen }?.order ?: 0L,
            pending?.takeIf { it !== keepPending }?.order ?: 0L,
        )
        if (slot.fence > order) return reject(ProtectionIssue.STALE_FAULT)

        // The tombstone covers old state only. Keep the newer receipt and its lifecycle intact.
        slot.fault = FaultFence(fault.generation, fault.fence)
        slot.open = keepOpen
        slot.pending = keepPending
        slot.published = null
        slot.generation = (keepOpen ?: keepPending)?.generation
        if (keepPending == null) slot.cursor = null
        markWithdrawal(slot, reason, fault.key, fault.generation, order)
        return withdrawn(slot)
    }

    private fun wasAcquiredAfter(
        context: IssuedFaultContext,
        capability: AuthorityCoordinator.AcquisitionCapability,
    ): Boolean {
        val fence = context.fence ?: return false
        return coordinator.wasAcquiredAfter(capability, fence, context.key.scope, context.key.request)
    }

    /** 카운터만 상한으로 옮긴다. capability를 만들거나 권한을 허가하지 않는다. */
    internal fun placeOrderAtCeiling(scope: AuthorityScope, request: AuthorityRequest) {
        val slot = slots[StreamKey(scope, request)] ?: return
        slot.nextOrder = Long.MAX_VALUE
        slot.orderLocked = false
    }

    internal fun peekNextOrder(scope: AuthorityScope, request: AuthorityRequest): Long? {
        return slots[StreamKey(scope, request)]?.nextOrder
    }

    private fun finish(
        slot: Slot,
        pending: BoundAcquisition,
        key: StreamKey,
        referenceTime: Instant,
    ): ProtectionDecision {
        val observation = pending.observation ?: return reject(ProtectionIssue.STALE_RECEIPT)
        val receiptIssue = receiptTimeIssue(pending)
        val timeReason = receiptIssue?.let(::receiptWithdrawal) ?: expiryReason(slot, observation, referenceTime)
        if (timeReason != null) {
            clearSlot(slot, timeReason, key, pending.generation)
            return withdrawn(slot)
        }
        if (!coordinator.permits(pending.capability, key.scope, key.request)) {
            clearSlot(slot, WithdrawalReason.NOT_PERMITTED, key, pending.generation)
            return withdrawn(slot)
        }
        val record = IssuedRecord(
            seal = seal,
            capability = pending.capability,
            scope = pending.scope,
            request = pending.request,
            order = pending.order,
            generation = pending.generation,
            acquisitionId = pending.acquisitionId,
            dataRevision = pending.dataRevision,
            observation = observation,
        )
        slot.pending = null
        slot.published = record
        slot.withdrawal = null
        slot.finalTime = referenceTime
        return ProtectionDecision(ProtectionOutcome.PUBLISHED, null, record, null)
    }

    private fun recheck(
        slot: Slot,
        published: IssuedRecord,
        key: StreamKey,
        referenceTime: Instant,
    ): ProtectionDecision {
        val timeReason = expiryReason(slot, published.observation, referenceTime)
        if (timeReason != null) {
            clearSlot(slot, timeReason, key, published.generation)
            return withdrawn(slot)
        }
        if (!coordinator.permits(published.capability, key.scope, key.request)) {
            clearSlot(slot, WithdrawalReason.NOT_PERMITTED, key, published.generation)
            return withdrawn(slot)
        }
        slot.finalTime = referenceTime
        return ProtectionDecision(ProtectionOutcome.PUBLISHED, null, published, null)
    }

    private fun readTick(): Long? {
        val tick = try {
            monotonicMillis()
        } catch (_: Exception) {
            return null
        }
        if (tick < 0 || lastTick?.let { tick < it } == true) return null
        lastTick = tick
        return tick
    }

    private fun receiptTimeIssue(receipt: BoundAcquisition): ProtectionIssue? {
        val tick = readTick() ?: return ProtectionIssue.RECEIPT_CLOCK_INVALID
        return if (tick >= receipt.deadline) ProtectionIssue.RECEIPT_EXPIRED else null
    }

    private fun receiptWithdrawal(issue: ProtectionIssue): WithdrawalReason =
        if (issue == ProtectionIssue.RECEIPT_EXPIRED) WithdrawalReason.RECEIPT_EXPIRED
        else WithdrawalReason.RECEIPT_CLOCK_INVALID

    private fun retryOrClose(slot: Slot, bound: BoundAcquisition, issue: ProtectionIssue): ProtectionDecision {
        if (bound.attempts < MAX_ACCEPT_ATTEMPTS) return reject(issue)
        slot.open = null
        return reject(ProtectionIssue.RETRY_EXHAUSTED)
    }

    private fun screen(observation: Observation<*>, referenceTime: Instant): ProtectionIssue? {
        if (!validateObservation(observation).accepted) {
            return ProtectionIssue.INVALID_OBSERVATION
        }
        if (observation.kind == ObservationKind.FORECAST) {
            return ProtectionIssue.FORECAST_SEPARATE
        }
        if (observation.kind != ObservationKind.OBSERVED || observation.status != ObservationStatus.VALID) {
            return ProtectionIssue.KIND_SEPARATE
        }
        if (observation.classifiedValue() !is ClassifiedValue.Reading) {
            return ProtectionIssue.VALUE_MISSING
        }
        return when (val derived = deriveStatus(observation, referenceTime)) {
            is StatusDerivation.Rejected -> ProtectionIssue.INVALID_OBSERVATION
            is StatusDerivation.DegradedToStale -> ProtectionIssue.TTL_SEPARATE
            is StatusDerivation.Unchanged ->
                if (derived.freshness == Freshness.FRESH) {
                    null
                } else {
                    ProtectionIssue.TTL_SEPARATE
                }
        }
    }

    private fun expiryReason(
        slot: Slot,
        observation: Observation<*>,
        referenceTime: Instant,
    ): WithdrawalReason? {
        if (isRollback(slot, referenceTime)) {
            return WithdrawalReason.CLOCK_ROLLBACK
        }
        return when (val derived = deriveStatus(observation, referenceTime)) {
            is StatusDerivation.DegradedToStale -> WithdrawalReason.EXPIRED
            is StatusDerivation.Rejected -> WithdrawalReason.EXPIRED
            is StatusDerivation.Unchanged ->
                if (derived.freshness == Freshness.FRESH) {
                    null
                } else {
                    WithdrawalReason.EXPIRED
                }
        }
    }

    private fun isRollback(slot: Slot, referenceTime: Instant): Boolean =
        slot.finalTime?.let { referenceTime < it } == true

    @Suppress("UNCHECKED_CAST")
    private fun <T> revise(
        slot: Slot,
        key: io.github.scarlel96.aura.domain.ObservationKey,
        dataRevision: Long,
        observation: Observation<T>,
    ): ProtectionIssue? {
        val current = slot.cursor as RevisionCursor<T>?
        val decision = applyRevision(current, key, dataRevision, observation)
        return when (decision.outcome) {
            RevisionOutcome.ACCEPTED -> null
            RevisionOutcome.DUPLICATE,
            RevisionOutcome.DUPLICATE_CONFLICT,
            RevisionOutcome.SUPERSEDED_REJECTED,
            -> ProtectionIssue.SUPERSEDED
            else -> ProtectionIssue.INVALID_OBSERVATION
        }
    }

    private fun <T> revisionCursor(
        key: io.github.scarlel96.aura.domain.ObservationKey,
        dataRevision: Long,
        observation: Observation<T>,
    ): RevisionCursor<T> {
        return RevisionCursor(key, dataRevision, observation)
    }

    private fun issueOrder(slot: Slot): Long? {
        if (slot.orderLocked) {
            return null
        }
        val order = slot.nextOrder
        if (order == Long.MAX_VALUE) {
            slot.orderLocked = true
        } else {
            slot.nextOrder = order + 1
        }
        return order
    }

    private fun reconcile(slot: Slot, key: StreamKey, view: AuthorityView = coordinator.view(key.scope)): Boolean {
        val granted = view.state == AuthorityState.GRANTED && !view.locked
        val generation = slot.generation
        val stale = generation != null && (!granted || generation != view.generation)
        if (stale && generation != null) {
            clearSlot(slot, WithdrawalReason.NOT_PERMITTED, key, generation)
        }
        val fault = slot.fault
        if (granted && fault != null && fault.generation != view.generation) {
            slot.fault = null
        }
        return stale
    }

    private fun lastIssuedOrder(slot: Slot): Long =
        if (slot.orderLocked) slot.nextOrder else slot.nextOrder - 1

    private fun clearSlot(slot: Slot, reason: WithdrawalReason, key: StreamKey, generation: Long) {
        slot.open = null
        slot.pending = null
        slot.published = null
        slot.generation = null
        slot.cursor = null
        markWithdrawal(slot, reason, key, generation, lastIssuedOrder(slot))
    }

    private fun markWithdrawal(slot: Slot, reason: WithdrawalReason, key: StreamKey, generation: Long, order: Long) {
        slot.fence = maxOf(slot.fence, order)
        slot.withdrawal = StreamWithdrawal(key.scope, key.request, slot.fence, reason, generation)
    }

    private fun withdrawn(slot: Slot): ProtectionDecision {
        return ProtectionDecision(ProtectionOutcome.WITHDRAWN, null, null, slot.withdrawal)
    }

    private fun reject(issue: ProtectionIssue): ProtectionDecision {
        return ProtectionDecision(ProtectionOutcome.REJECTED, issue, null, null)
    }

    private data class StreamKey(val scope: AuthorityScope, val request: AuthorityRequest)

    private class IssuedFaultContext(
        val seal: Any,
        val key: StreamKey,
        val generation: Long,
        val state: AuthorityState,
        val locked: Boolean,
        val fence: AuthorityCoordinator.AcquisitionFence?,
        val order: Long,
    ) : StreamFaultContext

    private class FaultFence(val generation: Long, val fence: AuthorityCoordinator.AcquisitionFence?)

    private class Slot {
        var nextOrder: Long = 1
        var orderLocked: Boolean = false
        var fence: Long = 0
        var seenAcquisition: Long = 0
        var generation: Long? = null
        var finalTime: Instant? = null
        var fault: FaultFence? = null
        var faultContext: IssuedFaultContext? = null
        var open: BoundAcquisition? = null
        var pending: BoundAcquisition? = null
        var published: IssuedRecord? = null
        var cursor: RevisionCursor<*>? = null
        var withdrawal: StreamWithdrawal? = null
    }

    private class BoundAcquisition(
        val seal: Any,
        val capability: AuthorityCoordinator.AcquisitionCapability,
        override val order: Long,
        val deadline: Long,
    ) : ProtectedReceipt {
        override val scope: AuthorityScope get() = capability.scope
        override val request: AuthorityRequest get() = capability.request
        override val generation: Long get() = capability.generation
        override val acquisitionId: Long get() = capability.acquisitionId
        var attempts: Int = 0
        var observation: Observation<*>? = null
        var dataRevision: Long = 0
    }

    private class IssuedRecord(
        val seal: Any,
        val capability: AuthorityCoordinator.AcquisitionCapability,
        override val scope: AuthorityScope,
        override val request: AuthorityRequest,
        override val order: Long,
        override val generation: Long,
        override val acquisitionId: Long,
        override val dataRevision: Long,
        val observation: Observation<*>,
    ) : ProtectedRecord {
        override fun payload(): Observation<*> = observation
    }

    private companion object {
        const val MAX_ACCEPT_ATTEMPTS = 6
    }
}

interface StreamFaultContext

interface ProtectedReceipt {
    val scope: AuthorityScope
    val request: AuthorityRequest
    val order: Long
    val generation: Long
    val acquisitionId: Long
}

interface ProtectedRecord : ProtectedReceipt {
    val dataRevision: Long

    fun payload(): Observation<*>
}

enum class ResultProvenance {
    CURRENT,
    HISTORICAL,
    UNKNOWN,
}

enum class ProtectionOutcome {
    ACCEPTED,
    PUBLISHED,
    WITHDRAWN,
    REJECTED,
}

enum class ProtectionIssue {
    UNKNOWN_MAPPING,
    NOT_PERMITTED,
    RETAG_REJECTED,
    FOREIGN_RECORD,
    STALE_RECEIPT,
    DUPLICATE_ACQUISITION,
    PROVENANCE_REJECTED,
    INVALID_OBSERVATION,
    FORECAST_SEPARATE,
    KIND_SEPARATE,
    TTL_SEPARATE,
    VALUE_MISSING,
    SUPERSEDED,
    ORDER_LOCKED,
    ABSENT,
    FAULT_FENCE,
    FOREIGN_FAULT,
    STALE_FAULT,
    RECEIPT_CLOCK_INVALID,
    RECEIPT_DEADLINE_OVERFLOW,
    RECEIPT_EXPIRED,
    RECEIPT_CANCELLED,
    RETRY_EXHAUSTED,
    CLOCK_ROLLBACK,
}

enum class WithdrawalReason {
    AUTHORITY_INVALIDATED,
    STREAM_ERROR,
    STREAM_UNAVAILABLE,
    ORDER_FENCE,
    NOT_PERMITTED,
    EXPIRED,
    CLOCK_ROLLBACK,
    RECEIPT_EXPIRED,
    RECEIPT_CANCELLED,
    RECEIPT_CLOCK_INVALID,
}

class StreamWithdrawal(
    val scope: AuthorityScope,
    val request: AuthorityRequest,
    val order: Long,
    val reason: WithdrawalReason,
    val generation: Long,
)

class ProtectionDecision(
    val outcome: ProtectionOutcome,
    val issue: ProtectionIssue?,
    val record: ProtectedRecord?,
    val withdrawal: StreamWithdrawal?,
    val receipt: ProtectedReceipt? = null,
)
