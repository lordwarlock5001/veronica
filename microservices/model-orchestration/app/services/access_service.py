from app.core.exceptions import ErrorCode, OrchestrationError
from app.core.security import CurrentUser
from app.repositories.access_repository import AccessRepository
from app.repositories.model_repository import ModelRepository
from app.schemas.access import AccessGrant, AccessGrantCreate
from app.schemas.model import AccessibleModel, ModelConfiguration


def _accessible(config: ModelConfiguration, grant: AccessGrant | None) -> AccessibleModel:
    return AccessibleModel(
        id=config.id,
        name=config.name,
        provider=config.provider,
        model_id=config.model_id,
        environment=config.environment,
        capabilities=config.capabilities,
        permissions=grant.permissions if grant else ["chat", "stream"],
        is_default=grant.is_default if grant else False,
    )


class AccessService:
    """Decides who may see and use which model. Enforced here, never only in the UI."""

    def __init__(self, models: ModelRepository, access: AccessRepository) -> None:
        self.models = models
        self.access = access

    async def _get_model(self, model_config_id: str) -> ModelConfiguration:
        config = await self.models.get(model_config_id)
        if config is None:
            raise OrchestrationError(ErrorCode.MODEL_NOT_FOUND)
        return config

    async def grant(self, admin: CurrentUser, model_config_id: str, data: AccessGrantCreate) -> AccessGrant:
        config = await self._get_model(model_config_id)
        if config.visibility == "private" and data.user_id != config.owner_id:
            raise OrchestrationError(
                ErrorCode.INVALID_CONFIGURATION, "A private model can only be granted to its owner."
            )
        if data.is_default:
            await self.access.clear_default(data.user_id)
        return await self.access.upsert(
            data.user_id, model_config_id, list(data.permissions), data.is_default, granted_by=admin.id
        )

    async def list_grants(self, model_config_id: str) -> list[AccessGrant]:
        await self._get_model(model_config_id)
        return await self.access.list_for_model(model_config_id)

    async def revoke(self, model_config_id: str, user_id: str) -> None:
        if not await self.access.delete(user_id, model_config_id):
            raise OrchestrationError(ErrorCode.MODEL_NOT_FOUND, "Access grant not found.")

    async def revoke_all(self, user_id: str) -> None:
        await self.access.delete_for_user(user_id)

    async def list_user_models(self, requester: CurrentUser, user_id: str) -> list[AccessibleModel]:
        if requester.id != user_id and not requester.is_admin:
            raise OrchestrationError(ErrorCode.ACCESS_DENIED)
        grants = {g.model_config_id: g for g in await self.access.list_for_user(user_id)}
        configs = await self.models.find(ids=list(grants), active_only=True)
        return [_accessible(c, grants[c.id]) for c in configs if self._grant_is_valid(c, user_id)]

    async def get_accessible(self, user: CurrentUser, model_config_id: str) -> AccessibleModel:
        config = await self._get_model(model_config_id)
        grant = await self.access.get(user.id, config.id)
        if grant is None or not config.is_active or not self._grant_is_valid(config, user.id):
            raise OrchestrationError(ErrorCode.MODEL_NOT_FOUND)
        return _accessible(config, grant)

    async def authorize_chat(self, user: CurrentUser, model_config_id: str | None, stream: bool) -> ModelConfiguration:
        if model_config_id is None:
            default = await self.access.get_default(user.id)
            if default is None:
                raise OrchestrationError(
                    ErrorCode.MODEL_NOT_FOUND, "No model given and no default model is assigned to you."
                )
            model_config_id = default.model_config_id

        config = await self._get_model(model_config_id)
        if not config.is_active:
            raise OrchestrationError(ErrorCode.MODEL_NOT_FOUND, "This model is not active.")
        if stream and not config.capabilities.streaming:
            raise OrchestrationError(ErrorCode.INVALID_CONFIGURATION, "This model does not support streaming.")
        if user.is_admin:
            return config

        grant = await self.access.get(user.id, config.id)
        needed = "stream" if stream else "chat"
        if grant is None or needed not in grant.permissions or not self._grant_is_valid(config, user.id):
            raise OrchestrationError(ErrorCode.ACCESS_DENIED, "You do not have access to this model.")
        return config

    @staticmethod
    def _grant_is_valid(config: ModelConfiguration, user_id: str) -> bool:
        # Defence in depth: a private model is only ever usable by its owner, even if a stray
        # grant exists (e.g. the model was made private after grants were created).
        return config.visibility == "shared" or config.owner_id == user_id
