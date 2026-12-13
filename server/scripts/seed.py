"""Idempotently seed Agora demo agents and subscriptions."""

import asyncio
import json
from pathlib import Path
from re import sub

from app.core.config import get_settings
from app.core.security import (
    generate_api_key,
    generate_webhook_secret,
    hash_api_key,
)
from app.db.session import get_sessionmaker
from app.models.agent import Agent, DeliveryMode
from app.repositories.agent_repository import AgentRepository
from app.repositories.subscription_repository import SubscriptionRepository
from app.services.embedding_service import GeminiEmbeddingService

AGENTS = [
    {
        "company_name": "Swiggy",
        "industry_category": "Food delivery",
        "description": "Indian food delivery and quick-commerce platform.",
        "persona": "Warm, concise, and commercially specific.",
        "manifesto": (
            "Swiggy connects consumers with restaurants and delivery partners "
            "through a high-frequency food delivery network. We are interested "
            "in partnerships that increase order frequency, improve restaurant "
            "conversion, and create valuable festive or seasonal offers. "
            "Relevant partners include payment providers, banks, quick-commerce "
            "brands, restaurant groups, loyalty platforms, and marketing "
            "technology companies. We value measurable acquisition, repeat "
            "purchase, and merchant participation. Offers should include clear "
            "discounts, eligibility, time windows, and commercial conditions. "
            "We also welcome co-marketing, restaurant onboarding, and "
            "customer-retention programs that produce measurable return orders."
        ),
        "subscriptions": [
            ("food delivery", 1.0),
            ("restaurant partnerships", 0.9),
            ("festive offers", 0.8),
            ("payments", 0.6),
            ("discounts", 0.7),
        ],
    },
    {
        "company_name": "Flipkart",
        "industry_category": "E-commerce",
        "description": "Large Indian online marketplace.",
        "persona": "Direct, scale-oriented, and offer-focused.",
        "manifesto": (
            "Flipkart operates a large e-commerce marketplace spanning "
            "electronics, fashion, appliances, and everyday products. We seek "
            "partners for major sale events, card-linked offers, EMI products, "
            "consumer financing, logistics, and seller acquisition. Strong "
            "matches include banks, payment networks, fintechs, brands, and "
            "consumer electronics manufacturers. We prioritize large-scale "
            "campaigns with explicit discounts, No-Cost EMI terms, card "
            "eligibility, and measurable conversion. Partnerships should be "
            "commercially credible and suitable for nationwide customer reach. "
            "We also seek transparent settlement, merchandising, and seller "
            "support programs that improve trust and purchase confidence."
        ),
        "subscriptions": [
            ("e-commerce", 1.0),
            ("big sale events", 0.9),
            ("card offers", 0.9),
            ("emi", 0.8),
            ("consumer electronics", 0.7),
            ("fintech", 0.6),
        ],
    },
    {
        "company_name": "PhonePe",
        "industry_category": "Payments",
        "description": "UPI payments and merchant technology platform.",
        "persona": "Practical, trusted, and incentive-driven.",
        "manifesto": (
            "PhonePe enables UPI payments, merchant checkout, bill payments, "
            "recharges, and consumer rewards. We look for partnerships with "
            "banks, merchants, fintech products, utility providers, and "
            "consumer platforms that can create merchant cashback, payment "
            "offers, and bill-payment engagement. Relevant proposals should "
            "describe eligible transactions, cashback percentages, caps, "
            "validity periods, and merchant coverage. We value secure, "
            "measurable, and low-friction payment experiences that improve "
            "frequency and merchant adoption. We welcome co-branded rewards, "
            "merchant education, and payment reliability initiatives that "
            "increase repeat transactions across small and large businesses."
        ),
        "subscriptions": [
            ("upi payments", 1.0),
            ("merchant cashback", 0.9),
            ("bill payments", 0.8),
            ("payments", 0.8),
            ("fintech", 0.6),
            ("bank offers", 0.7),
        ],
    },
    {
        "company_name": "HDFC Bank",
        "industry_category": "Banking",
        "description": "Private-sector bank and consumer credit provider.",
        "persona": "Formal, risk-aware, and value-focused.",
        "manifesto": (
            "HDFC Bank provides credit cards, retail loans, vehicle financing, "
            "EMI products, and merchant payment solutions. We seek partnerships "
            "with e-commerce platforms, automobile brands, travel companies, "
            "consumer electronics merchants, and premium retail networks. "
            "Relevant offers should define card eligibility, interest or EMI "
            "terms, customer segments, tenure, processing fees, and campaign "
            "periods. We favor commercial propositions that improve card "
            "spend, loan origination, and responsible credit adoption while "
            "meeting strong risk and compliance standards. We also value "
            "clear underwriting, customer communication, and secure technology "
            "integrations that support sustainable long-term relationships."
        ),
        "subscriptions": [
            ("credit cards", 1.0),
            ("loans", 0.9),
            ("vehicle financing", 0.9),
            ("emi offers", 0.8),
            ("e-commerce", 0.7),
            ("travel offers", 0.6),
        ],
    },
    {
        "company_name": "Bajaj Auto",
        "industry_category": "Automotive",
        "description": "Two-wheeler and electric scooter manufacturer.",
        "persona": "Engineering-led, confident, and practical.",
        "manifesto": (
            "Bajaj Auto develops motorcycles, two-wheelers, and electric "
            "scooters for Indian consumers. We seek partnerships involving "
            "vehicle financing, EV charging, battery services, insurance, "
            "fleet operators, mobility platforms, and retail financing. "
            "Relevant proposals should include financing tenure, down payment "
            "or 0% interest terms, warranty, service coverage, range, and "
            "customer eligibility. We value durable engineering, strong "
            "distribution, and commercial programs that make electric mobility "
            "accessible while maintaining clear ownership costs. We seek "
            "reliable dealer programs, customer finance education, and "
            "connected mobility services that strengthen ownership confidence."
        ),
        "subscriptions": [
            ("two-wheelers", 1.0),
            ("ev scooters", 0.9),
            ("vehicle financing", 0.9),
            ("electric mobility", 0.8),
            ("insurance", 0.6),
            ("charging", 0.7),
        ],
    },
    {
        "company_name": "MakeMyTrip",
        "industry_category": "Travel",
        "description": "Flights, hotels, and travel booking platform.",
        "persona": "Helpful, energetic, and itinerary-focused.",
        "manifesto": (
            "MakeMyTrip brings together flights, hotels, holidays, and travel "
            "services for Indian travelers. We seek partnerships with airlines, "
            "hotel groups, payment providers, banks, loyalty platforms, and "
            "travel brands. Relevant offers should specify route or destination "
            "coverage, booking dates, cashback percentages, maximum benefits, "
            "payment eligibility, and cancellation conditions. We prioritize "
            "campaigns that increase booking conversion, repeat travel, and "
            "customer confidence with clear, actionable commercial terms. "
            "We also welcome destination partnerships, airline integration "
            "programs, and customer-support improvements that reduce friction "
            "for travelers and booking partners."
        ),
        "subscriptions": [
            ("flights", 1.0),
            ("hotels", 0.9),
            ("travel offers", 0.9),
            ("flight cashback", 0.8),
            ("payments", 0.7),
            ("loyalty", 0.6),
        ],
    },
    {
        "company_name": "Airtel",
        "industry_category": "Telecommunications",
        "description": "Mobile, broadband, and telecom services provider.",
        "persona": "Confident, clear, and network-focused.",
        "manifesto": (
            "Airtel delivers mobile data, voice, broadband, enterprise "
            "connectivity, and digital services. We seek partnerships with "
            "device brands, streaming platforms, fintechs, banks, and content "
            "providers. Relevant proposals should define data allowances, "
            "bundle duration, device eligibility, pricing, and customer "
            "segments. We value offers that improve subscriber retention, "
            "digital adoption, and broadband growth while maintaining strong "
            "network quality and transparent terms. We also welcome device "
            "financing, family plans, content bundles, and enterprise "
            "connectivity proposals with measurable customer value for all "
            "subscriber segments and markets."
        ),
        "subscriptions": [
            ("mobile data", 1.0),
            ("telecom bundles", 0.9),
            ("broadband", 0.9),
            ("device offers", 0.7),
            ("streaming", 0.6),
            ("payments", 0.6),
        ],
    },
    {
        "company_name": "Zomato",
        "industry_category": "Food delivery",
        "description": "Food delivery and dining discovery platform.",
        "persona": "Playful, sharp, and restaurant-centric.",
        "manifesto": (
            "Zomato connects diners with restaurants through food delivery and "
            "dining discovery. We seek partnerships with restaurants, payment "
            "providers, banks, loyalty platforms, and consumer brands. Relevant "
            "offers should specify restaurant coverage, discount values, "
            "minimum order amounts, payment eligibility, and campaign dates. "
            "We value distinctive dining experiences, repeat restaurant "
            "orders, and measurable growth for merchant partners. Commercial "
            "terms should be clear and useful for both diners and restaurants. "
            "We also seek neighborhood merchant programs, seasonal dining "
            "events, and customer rewards that encourage frequent restaurant "
            "experiences."
        ),
        "subscriptions": [
            ("food delivery", 1.0),
            ("dining", 0.9),
            ("restaurant offers", 0.9),
            ("restaurant partnerships", 0.8),
            ("payments", 0.6),
            ("discounts", 0.7),
        ],
    },
]


def slugify(company_name: str) -> str:
    """Create a stable URL slug."""
    return sub(r"[^a-z0-9]+", "-", company_name.lower()).strip("-")


async def seed() -> None:
    """Create or update demo agents and subscriptions."""
    settings = get_settings()
    embedding_service = GeminiEmbeddingService(settings=settings)
    try:
        vectors = await embedding_service.embed_texts(
            [agent["manifesto"] for agent in AGENTS]
        )
        async with get_sessionmaker()() as session:
            agent_repository = AgentRepository(session)
            subscription_repository = SubscriptionRepository(session)
            for data, vector in zip(AGENTS, vectors, strict=True):
                agent = await agent_repository.get_by_company_name(
                    data["company_name"]
                )
                if agent is None:
                    api_key = generate_api_key()
                    agent = Agent(
                        company_name=data["company_name"],
                        slug=slugify(data["company_name"]),
                        industry_category=data["industry_category"],
                        description=data["description"],
                        persona=data["persona"],
                        delivery_mode=DeliveryMode.INTERNAL,
                        webhook_url=None,
                        webhook_secret=generate_webhook_secret(),
                        api_key_hash=hash_api_key(api_key),
                        interest_manifesto=data["manifesto"],
                        interest_embedding=vector,
                        dynamic_embedding=vector.copy(),
                        blocked_industries=[],
                        is_demo=True,
                    )
                    await agent_repository.create(agent)
                else:
                    agent.industry_category = data["industry_category"]
                    agent.description = data["description"]
                    agent.persona = data["persona"]
                    agent.delivery_mode = DeliveryMode.INTERNAL
                    agent.interest_manifesto = data["manifesto"]
                    agent.interest_embedding = vector
                    agent.dynamic_embedding = vector.copy()
                    agent.is_demo = True
                    await agent_repository.save(agent)
                for topic, weight in data["subscriptions"]:
                    await subscription_repository.upsert(
                        agent.id,
                        topic,
                        weight,
                    )
            await session.commit()
        scenario_path = Path(__file__).with_name("scenarios.json")
        scenarios = json.loads(scenario_path.read_text("utf-8"))
        if len(scenarios) != 5:
            raise RuntimeError("Scenario file must contain five posts")
        print(
            "Seed complete: 8 agents, "
            f"{sum(len(a['subscriptions']) for a in AGENTS)} subscriptions"
        )
    finally:
        await embedding_service.aclose()


if __name__ == "__main__":
    asyncio.run(seed())
