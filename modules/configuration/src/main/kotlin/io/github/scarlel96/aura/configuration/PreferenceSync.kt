package io.github.scarlel96.aura.configuration

/** Single in-memory coordinator for requested preferences, not transport authority. */
class PreferenceSync(initial: Snapshot = Snapshot(0, null)) {
    data class Snapshot(val revision: Long, val preferences: UserPreferences?) {
        init {
            require(revision >= 0 && (revision == 0L) == (preferences == null))
        }
    }

    // The trusted adapter binds this process-local identity to one connection.
    class Session internal constructor()
    enum class Outcome { APPLIED, UNCHANGED, STALE, AHEAD, INVALID_REVISION, INVALID_INPUT, SESSION_REJECTED, EXHAUSTED }
    data class Decision(val outcome: Outcome, val retained: Snapshot,
        val rejection: PreferenceContract.Rejection? = null)

    private var current = initial
    private var active: Session? = null

    @Synchronized fun snapshot(): Snapshot = current

    /** Replace the previous session. Do not reuse a session after reconnect. */
    @Synchronized fun connect(): Session = Session().also { active = it }

    @Synchronized fun disconnect(session: Session): Boolean {
        if (active !== session) return false
        active = null
        return true
    }

    @Synchronized fun applyLocal(baseRevision: Long, input: Map<String, Any?>): Decision =
        apply(baseRevision, input)

    /** The adapter authenticates the sender and preserves the original session binding. */
    @Synchronized fun applyRemote(session: Session, baseRevision: Long, input: Map<String, Any?>): Decision {
        if (active !== session) return Decision(Outcome.SESSION_REJECTED, current)
        return apply(baseRevision, input)
    }

    private fun apply(baseRevision: Long, input: Map<String, Any?>): Decision {
        if (baseRevision < 0) return Decision(Outcome.INVALID_REVISION, current)
        if (baseRevision < current.revision) return Decision(Outcome.STALE, current)
        if (baseRevision > current.revision) return Decision(Outcome.AHEAD, current)
        return when (val parsed = PreferenceContract.apply(input, current.preferences)) {
            is PreferenceContract.Result.Rejected -> Decision(Outcome.INVALID_INPUT, current, parsed.reason)
            is PreferenceContract.Result.Accepted -> {
                if (parsed.retained == current.preferences) return Decision(Outcome.UNCHANGED, current)
                if (current.revision == Long.MAX_VALUE) return Decision(Outcome.EXHAUSTED, current)
                current = Snapshot(current.revision + 1, parsed.retained)
                Decision(Outcome.APPLIED, current)
            }
        }
    }
}
