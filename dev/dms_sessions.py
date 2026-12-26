"""Application-lifetime, in-memory DMS sessions."""

from universal_dms_connector import MemoryCredentialProvider, SecurityPolicy, UniversalDmsConnector


class DmsSessions:
    def __init__(self) -> None:
        self._sessions: dict[str, tuple[UniversalDmsConnector, MemoryCredentialProvider]] = {}
        self._policies: dict[str, SecurityPolicy | None] = {}

    def get(self, profile_id: str) -> tuple[UniversalDmsConnector, MemoryCredentialProvider] | None:
        return self._sessions.get(profile_id)

    def add(
        self, profile_id: str, connector: UniversalDmsConnector,
        provider: MemoryCredentialProvider,
        *,
        policy_context: SecurityPolicy | None = None,
    ) -> None:
        if profile_id in self._sessions:
            raise ValueError("A DMS session for this profile is already active.")
        self._sessions[profile_id] = (connector, provider)
        self._policies[profile_id] = policy_context

    def profile_ids(self) -> tuple[str, ...]:
        return tuple(self._sessions)

    def policy_context(self, profile_id: str) -> SecurityPolicy | None:
        return self._policies.get(profile_id)

    def disconnect(self, profile_id: str) -> None:
        session = self._sessions.pop(profile_id, None)
        self._policies.pop(profile_id, None)
        if session is not None:
            connector, provider = session
            try:
                connector.disconnect()
            finally:
                provider.close()

    def sensitive_values(self) -> tuple[str, ...]:
        values = []
        for connector, provider in self._sessions.values():
            values.extend(provider._credentials.values())
            if connector._session_token:
                values.append(connector._session_token)
        return tuple(values)

    def shutdown(self) -> None:
        for profile_id in tuple(self._sessions):
            self.disconnect(profile_id)
