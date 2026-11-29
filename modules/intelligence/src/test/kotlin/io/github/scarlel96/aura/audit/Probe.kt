package io.github.scarlel96.aura.audit

import io.github.scarlel96.aura.domain.*
import io.github.scarlel96.aura.intelligence.*
import java.time.Instant

private class Harness {
    val coordinator = AuthorityCoordinator.open((AuthoritySession.parse("audit-session") as DomainParse.Accepted).value)
    val scope = (AuthorityScope.parse("audit-authority", "audit-principal", "health") as DomainParse.Accepted).value
    val request = (AuthorityRequest.parse("pulse") as DomainParse.Accepted).value
    val sibling = (AuthorityRequest.parse("gait") as DomainParse.Accepted).value
    val boundary = ProtectedBoundary(coordinator, listOf(scope to request, scope to sibling), { 0L }, 1000L)
    val now = Instant.parse("2026-11-28T00:10:00Z")
    fun acquire(req: AuthorityRequest = request): AuthorityCoordinator.AcquisitionCapability {
        val ticket = checkNotNull(coordinator.issueCheck(scope).value)
        check(coordinator.complete(ticket, TrustedCheckResult.GRANTED).outcome == AuthorityOutcome.ACCEPTED)
        return checkNotNull(coordinator.acquire(scope, req).value)
    }
    fun publish(cap: AuthorityCoordinator.AcquisitionCapability, value: Double, rev: Long, req: AuthorityRequest = request): ProtectedRecord {
        val begin = boundary.begin(cap, scope, req)
        check(begin.outcome == ProtectionOutcome.ACCEPTED) { "setup begin: ${begin.issue}" }
        val observation = Observation(value, "1", (SourceId.parse("audit-source") as DomainParse.Accepted).value,
            Instant.parse("2026-11-28T00:00:00Z"), Instant.parse("2026-11-28T00:00:01Z"),
            Instant.parse("2026-11-28T02:00:00Z"), ObservationStatus.VALID, ObservationKind.OBSERVED)
        val accepted = boundary.accept(checkNotNull(begin.receipt), observation, rev, now, ResultProvenance.CURRENT)
        check(accepted.outcome == ProtectionOutcome.ACCEPTED) { "setup accept: ${accepted.issue}" }
        return checkNotNull(boundary.read(scope, req, now).record)
    }
}
fun main(args: Array<String>) {
    val h = Harness()
    when (args.single()) {
        "control" -> {
            val pre = h.acquire()
            val ctx = h.boundary.captureStreamFaultContext(h.scope, h.request)
            val fault = h.boundary.noteStreamFault(ctx, ObservationStatus.ERROR)
            check(fault.outcome == ProtectionOutcome.WITHDRAWN)
            check(h.boundary.begin(pre, h.scope, h.request).issue == ProtectionIssue.FAULT_FENCE)
            val fresh = h.acquire()
            check(h.publish(fresh, 7.0, 1).payload().value == 7.0)
            println("CONTROL PASS immediate fault, pre-fault rejection, post-fault publication")
        }
        "late-context" -> {
            val old = h.acquire()
            h.publish(old, 3.0, 1)
            val context = h.boundary.captureStreamFaultContext(h.scope, h.request)
            val fresh = h.acquire()
            check(old.generation == fresh.generation)
            h.publish(fresh, 7.0, 2)
            h.publish(h.acquire(h.sibling), 9.0, 1, h.sibling)
            val fault = h.boundary.noteStreamFault(context, ObservationStatus.ERROR)
            val current = h.boundary.read(h.scope, h.request, h.now)
            val sibling = h.boundary.read(h.scope, h.sibling, h.now)
            println("ACTUAL late-context fault=${fault.outcome}/${fault.issue} withdrawal=${fault.withdrawal?.reason} current=${current.record?.payload()?.value} sibling=${sibling.record?.payload()?.value} generation=${h.coordinator.view(h.scope).generation}")
            check(fault.issue == ProtectionIssue.STALE_FAULT && current.record?.payload()?.value == 7.0 && sibling.record?.payload()?.value == 9.0) { "R03-FAULT-ORDER-01: old same-generation fault must not erase newer publication" }
        }
        "event-fence" -> {
            val pre = h.acquire()
            val context = h.boundary.captureStreamFaultContext(h.scope, h.request)
            val post = h.acquire()
            check(pre.generation == post.generation)
            val fault = h.boundary.noteStreamFault(context, ObservationStatus.ERROR)
            check(fault.outcome == ProtectionOutcome.WITHDRAWN)
            val old = h.boundary.begin(pre, h.scope, h.request)
            val fresh = h.boundary.begin(post, h.scope, h.request)
            println("ACTUAL event-fence pre=${old.outcome}/${old.issue} post=${fresh.outcome}/${fresh.issue} generation=${h.coordinator.view(h.scope).generation}")
            check(old.issue == ProtectionIssue.FAULT_FENCE && fresh.outcome == ProtectionOutcome.ACCEPTED) { "R03-FAULT-ORDER-02: snapshot must identify acquisitions after fault capture" }
        }
        else -> error("unknown probe")
    }
}
