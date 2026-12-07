from agrilink.auth import AuthService, PasswordHasher
from agrilink.models import (Agent, Alert, Buyer, Crop, Farmer, Listing, Order, Planting, Review,
                             SmsMessage, User, YieldRecord)
from agrilink.repository import MemoryRepository
from agrilink.seed import seed
from agrilink.service import AgriLinkService

ENTITIES = (Farmer, Buyer, Agent, Crop, Listing, YieldRecord, Order, Alert, User, SmsMessage, Planting, Review)
PasswordHasher.ITERATIONS = 1000          # fast hashing for tests only


def make_stack(with_seed=True):
    repos = {cls: MemoryRepository(cls) for cls in ENTITIES}
    service = AgriLinkService(repos)
    auth = AuthService(repos[User], repos[Farmer], repos[Buyer], repos[Agent])
    if with_seed:
        seed(service, auth)
    return service, auth
