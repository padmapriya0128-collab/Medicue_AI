"""Seed the MediCue AI knowledge base with general health documents.

Uses trustworthy public-health sources (CDC, WHO, NHS, Mayo Clinic).
Run:  python -m scripts.seed_knowledge
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import AsyncSessionLocal
from app.services.knowledge import ingest_document


GENERAL_HEALTH_DOCUMENTS = [
    {
        "title": "General Health Maintenance: Nutrition, Exercise, and Sleep",
        "source": "Centers for Disease Control and Prevention (CDC)",
        "category": "general-health",
        "content": (
            "Maintaining good health involves several evidence-based practices. "
            "Eat a variety of nutritious foods including fruits, vegetables, whole grains, "
            "lean proteins, and healthy fats. Limit added sugars, sodium, and saturated fats. "
            "Adults should aim for at least 150 minutes of moderate-intensity aerobic activity "
            "or 75 minutes of vigorous-intensity activity each week, plus muscle-strengthening "
            "activities on 2 or more days per week. Get 7 to 9 hours of sleep per night. "
            "Stay hydrated by drinking water throughout the day. Avoid tobacco use and limit "
            "alcohol consumption. Wash hands frequently with soap and water to prevent the "
            "spread of germs. Source: Centers for Disease Control and Prevention, "
            "https://www.cdc.gov/nccdphp/dnpao/index.html"
        ),
        "version": 1,
    },
    {
        "title": "Preventive Care: Checkups, Screenings, and Vaccinations",
        "source": "National Health Service (NHS)",
        "category": "preventive-care",
        "content": (
            "Regular preventive care helps detect health problems early when they are easier "
            "to treat. Attend routine checkups with a healthcare professional. Recommended "
            "screenings may include blood pressure checks, cholesterol tests, diabetes "
            "screening, and cancer screenings based on age and risk factors. Stay up to date "
            "with vaccinations including influenza, COVID-19, and other routinely recommended "
            "immunizations. Discuss your personal and family medical history with your doctor "
            "to determine which screenings and vaccines are appropriate for you. "
            "Source: National Health Service, https://www.nhs.uk/conditions/nhs-health-check/"
        ),
        "version": 1,
    },
    {
        "title": "Mental Health and Stress Management",
        "source": "World Health Organization (WHO)",
        "category": "mental-health",
        "content": (
            "Mental health is an essential part of overall health. Practice stress management "
            "techniques such as deep breathing, mindfulness meditation, physical activity, and "
            "adequate sleep. Maintain social connections with family, friends, and community. "
            "Seek professional help if you experience persistent sadness, anxiety, hopelessness, "
            "or thoughts of self-harm. Limit alcohol and avoid recreational drugs, which can "
            "worsen mental health conditions. Source: World Health Organization, "
            "https://www.who.int/news-room/fact-sheets/detail/mental-health-strengthening-our-response"
        ),
        "version": 1,
    },
    {
        "title": "Healthy Lifestyle Habits for Disease Prevention",
        "source": "Mayo Clinic",
        "category": "healthy-lifestyle",
        "content": (
            "Adopting healthy lifestyle habits can reduce the risk of chronic diseases "
            "including heart disease, diabetes, and certain cancers. Maintain a healthy body "
            "weight through balanced nutrition and regular physical activity. Do not smoke or "
            "use tobacco products; quitting at any age improves health outcomes. Limit alcohol "
            "to moderate levels or avoid it altogether. Protect your skin from excessive sun "
            "exposure with sunscreen and protective clothing. Practice good dental hygiene by "
            "brushing twice daily and flossing. Source: Mayo Clinic, "
            "https://www.mayoclinic.org/healthy-lifestyle"
        ),
        "version": 1,
    },
]


async def seed() -> None:
    async with AsyncSessionLocal() as session:
        for doc in GENERAL_HEALTH_DOCUMENTS:
            try:
                await ingest_document(
                    db=session,
                    title=doc["title"],
                    source=doc["source"],
                    category=doc["category"],
                    content=doc["content"],
                    version=doc["version"],
                    chunk_size=1200,
                    chunk_overlap=150,
                )
                print(f"Seeded: {doc['title']}")
            except Exception as exc:  # noqa: BLE001
                print(f"Skipped '{doc['title']}': {exc}")
        await session.commit()


if __name__ == "__main__":
    asyncio.run(seed())
