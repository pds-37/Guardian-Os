class SpiffeIdentityService:
    def __init__(self, trust_domain: str = "guardianos"):
        self.trust_domain = trust_domain

    def generate_spiffe_id(self, tenant_id: str, agent_name: str) -> str:
        """
        Generates a SPIFFE ID following the format:
        spiffe://{trust_domain}/{tenant_id}/{agent_name}
        """
        # In a real environment, this might involve communicating with SPIRE Server API
        # This is an identifier only, not proof of workload identity.
        return f"spiffe://{self.trust_domain}/{tenant_id}/{agent_name}"


spiffe_service = SpiffeIdentityService()
