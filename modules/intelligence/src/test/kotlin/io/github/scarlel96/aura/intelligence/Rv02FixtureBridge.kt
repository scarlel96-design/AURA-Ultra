package io.github.scarlel96.aura.intelligence

import io.github.scarlel96.aura.domain.AuthorityCoordinator
import io.github.scarlel96.aura.domain.AuthorityRequest
import io.github.scarlel96.aura.domain.AuthorityScope
import io.github.scarlel96.aura.domain.ObservationStatus

// Keep legacy test call sites on deterministic time. Production requires a supplied clock and fault context.
internal fun ProtectedBoundary(
    coordinator: AuthorityCoordinator,
    bindings: Collection<Pair<AuthorityScope, AuthorityRequest>>,
): ProtectedBoundary {
    var tick = 0L
    return ProtectedBoundary(coordinator, bindings, { tick++ }, 1000L)
}

internal fun ProtectedBoundary.noteStreamFault(
    scope: AuthorityScope,
    request: AuthorityRequest,
    status: ObservationStatus,
): ProtectionDecision = noteStreamFault(captureStreamFaultContext(scope, request), status)
