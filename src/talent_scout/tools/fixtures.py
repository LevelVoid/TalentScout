"""Realistic Adzuna v1 API JSON fixtures for zero-cost development and testing."""

from datetime import UTC, datetime, timedelta
from typing import Any


def _iso_days_ago(days: int) -> str:
    return (datetime.now(UTC) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _make_adzuna_job(
    *,
    job_id: str,
    title: str,
    company: str,
    location_name: str,
    area: list[str],
    description: str,
    days_ago: int,
    salary_min: float | None = None,
    salary_max: float | None = None,
    salary_is_predicted: str = "0",
    contract_time: str = "full_time",
    contract_type: str = "permanent",
    category_tag: str = "it-jobs",
    category_label: str = "IT Jobs",
) -> dict[str, Any]:
    job: dict[str, Any] = {
        "__CLASS__": "Adzuna::API::Response::Job",
        "id": job_id,
        "title": title,
        "description": description,
        "created": _iso_days_ago(days_ago),
        "redirect_url": f"https://www.adzuna.com/land/ad/{job_id}",
        "salary_is_predicted": salary_is_predicted,
        "contract_time": contract_time,
        "contract_type": contract_type,
        "company": {
            "__CLASS__": "Adzuna::API::Response::Company",
            "display_name": company,
        },
        "location": {
            "__CLASS__": "Adzuna::API::Response::Location",
            "display_name": location_name,
            "area": area,
        },
        "category": {
            "__CLASS__": "Adzuna::API::Response::Category",
            "tag": category_tag,
            "label": category_label,
        },
    }
    if salary_min is not None:
        job["salary_min"] = salary_min
    if salary_max is not None:
        job["salary_max"] = salary_max
    return job


def generate_mock_adzuna_response(
    *,
    country: str,
    what: str | None = None,
    what_or: str | None = None,
    where: str | None = None,
    page: int = 1,
    results_per_page: int = 50,
    max_days_old: int | None = None,
    distance: int | None = None,
) -> dict[str, Any]:
    """Return a realistic Adzuna v1 JSON response without calling the live API."""
    query_blob = f"{what or ''} {what_or or ''}".lower()
    loc_blob = (where or "").lower()

    # Scenario A: Large market (>200 postings) to exercise parallel Send batching
    if "high volume" in query_blob or "mass" in query_blob or "250" in query_blob:
        total = 240
        companies = [
            "CloudScale Inc",
            "Apex FinTech",
            "DataForge",
            "NorthStar Labs",
            "Meridian Systems",
            "Vertex Commerce",
        ]
        skill_sets = [
            "Python, SQL, PostgreSQL, Docker, AWS, FastAPI",
            "Python, Postgres, Kubernetes, GCP, Terraform, CI/CD",
            "Python, SQL, Snowflake, dbt, Airflow, AWS",
            "Python, React, TypeScript, Postgres, REST APIs, Docker",
        ]
        start_idx = (page - 1) * results_per_page
        end_idx = min(start_idx + results_per_page, total)
        results = []
        for i in range(start_idx, end_idx):
            disclosed = i % 3 != 0
            tier = ["I", "II", "Senior", "Staff"][i % 4]
            team = ["Core", "Platform", "Payments", "Growth", "Infra", "AI", "Data", "Cloud"][
                (i // 4) % 8
            ]
            results.append(
                _make_adzuna_job(
                    job_id=f"hv-{i + 1}",
                    title=f"Software Engineer {tier} — {team} #{(i // 32) + 1}",
                    company=companies[i % len(companies)],
                    location_name=where or "New York, NY",
                    area=["US", "New York", "New York"],
                    description=(
                        f"Join {companies[i % len(companies)]} to build scalable backend services. "
                        f"Required skills: {skill_sets[i % len(skill_sets)]}."
                    ),
                    days_ago=(i % 28) + 1,
                    salary_min=110000 + (i % 7) * 10000 if disclosed else None,
                    salary_max=140000 + (i % 7) * 12000 if disclosed else None,
                    salary_is_predicted="0" if disclosed else "1",
                )
            )
        return {
            "__CLASS__": "Adzuna::API::Response::JobSearchResults",
            "count": total,
            "mean": 148500.0,
            "results": results,
        }

    # Scenario B: Ultra-niche / sparse role to exercise the 2-retry broadening loop
    if "cobol" in query_blob or "niche" in query_blob or "quantum" in query_blob:
        broadened_level = 0
        if (max_days_old is None or max_days_old >= 60) or (distance and distance >= 50):
            broadened_level = 1
        if (max_days_old is None or max_days_old >= 90) and (not where or len(where) <= 6):
            broadened_level = 2

        if "zero" in query_blob:
            return {
                "__CLASS__": "Adzuna::API::Response::JobSearchResults",
                "count": 0,
                "mean": 0.0,
                "results": [],
            }

        count_by_level = {0: 2, 1: 5, 2: 9}[broadened_level]
        results = [
            _make_adzuna_job(
                job_id=f"niche-{i + 1}",
                title=f"Senior {what or 'Specialist'} ({['Core', 'Batch', 'Treasury', 'Payments', 'Ops'][i % 5]} #{i + 1})",
                company=["LegacyBank Corp", "Mainframe Systems", "CoreTrust Fin"][i % 3],
                location_name=where or "Remote, US",
                area=["US", where or "National"],
                description=(
                    "Seeking experienced specialist in COBOL, Mainframe, JCL, DB2, SQL, and Linux."
                ),
                days_ago=(i * 7) + 3,
                salary_min=125000 + i * 5000 if i % 2 == 0 else None,
                salary_max=155000 + i * 5000 if i % 2 == 0 else None,
                salary_is_predicted="0" if i % 2 == 0 else "1",
            )
            for i in range(count_by_level)
        ]
        return {
            "__CLASS__": "Adzuna::API::Response::JobSearchResults",
            "count": count_by_level,
            "mean": 142000.0,
            "results": results,
        }

    # Scenario C: India / Bangalore Data Analyst (Clear request example)
    if country == "in" or "bangalore" in loc_blob or "bengaluru" in loc_blob:
        companies = [
            "Flipkart",
            "Swiggy",
            "Razorpay",
            "PhonePe",
            "Meesho",
            "Atlassian India",
            "Goldman Sachs",
            "Cred",
        ]
        snippets = [
            "Looking for a Data Analyst strong in SQL, Python, PowerBI, and Excel to build dashboards.",
            "Analyze product funnels using SQL, Postgres, Tableau, and Python. Collaborate with PMs.",
            "Own BI reporting with PostgreSQL, Power BI, Looker, Python, and A/B testing.",
            "Experience with SQL, Python, Snowflake, dbt, and Tableau required for growth analytics.",
            "Strong SQL, Excel, Power BI, and stakeholder communication skills needed.",
        ]
        results = []
        for i in range(36):
            # Include 1 intentional duplicate to verify deduplication
            job_id = "in-da-1" if i == 35 else f"in-da-{i + 1}"
            disclosed = i % 3 != 2
            predicted = "1" if i % 5 == 0 else "0"
            sal_min = 900000 + (i % 8) * 150000 if disclosed else None
            sal_max = (sal_min + 350000) if sal_min else None
            base_title = ["Data Analyst", "Senior Data Analyst", "Business Data Analyst", "Product Data Analyst"][
                i % 4
            ]
            team = ["Growth", "Payments", "Supply Chain", "Risk", "Marketing", "Core"][(i // 4) % 6]
            results.append(
                _make_adzuna_job(
                    job_id=job_id,
                    title=base_title if i == 0 else f"{base_title} ({team})",
                    company=companies[i % len(companies)],
                    location_name="Bengaluru, Karnataka",
                    area=["India", "Karnataka", "Bengaluru"],
                    description=snippets[i % len(snippets)],
                    days_ago=(i % 25) + 1,
                    salary_min=sal_min,
                    salary_max=sal_max,
                    salary_is_predicted=predicted,
                )
            )
        return {
            "__CLASS__": "Adzuna::API::Response::JobSearchResults",
            "count": 184,
            "mean": 1450000.0,
            "results": results[:results_per_page],
        }

    # Scenario D: Default US / Texas Engineer (Ambiguous HITL example + mixed hourly/annual pay)
    companies = [
        "Dell Technologies",
        "Oracle",
        "Indeed",
        "Atlassian",
        "Tesla",
        "Cloudflare",
        "Visa",
        "SailPoint",
    ]
    snippets = [
        "Build distributed backend APIs with Python, FastAPI, PostgreSQL, Docker, and AWS.",
        "Full-stack Software Engineer experienced in TypeScript, React, Node.js, Postgres, and AWS.",
        "Design cloud-native microservices using Go, Kubernetes, Docker, Terraform, and PostgreSQL.",
        "Backend Engineer working with Python, SQL, Kafka, Redis, AWS, and CI/CD pipelines.",
        "Senior Engineer skilled in Java, Spring Boot, Kubernetes, SQL, and REST APIs.",
    ]
    results = []
    for i in range(42):
        # Include 2 intentional duplicates + 4 hourly postings to test salary normalization
        job_id = "us-eng-1" if i == 41 else f"us-eng-{i + 1}"
        if i in (3, 9, 17, 25):
            # Hourly rate ($60 - $85/hr) -> should be normalized to annual (* 2080)
            sal_min, sal_max, predicted = 60.0 + (i % 4) * 5, 80.0 + (i % 4) * 5, "0"
        elif i % 4 == 0:
            # No salary disclosed
            sal_min, sal_max, predicted = None, None, "0"
        elif i % 5 == 0:
            # Adzuna predicted salary
            sal_min, sal_max, predicted = 120000.0, 150000.0, "1"
        else:
            sal_min = 115000.0 + (i % 7) * 10000
            sal_max = sal_min + 30000.0
            predicted = "0"

        base_title = [
            "Software Engineer",
            "Senior Software Engineer",
            "Backend Software Engineer",
            "Full Stack Engineer",
        ][i % 4]
        team = ["Platform", "Cloud", "Data", "Payments", "Security", "Core"][(i // 4) % 6]
        results.append(
            _make_adzuna_job(
                job_id=job_id,
                title=base_title if i == 0 else f"{base_title} ({team})",
                company=companies[i % len(companies)],
                location_name=where or "Austin, Texas",
                area=["US", "Texas", where or "Austin"],
                description=snippets[i % len(snippets)],
                days_ago=(i % 28) + 1,
                salary_min=sal_min,
                salary_max=sal_max,
                salary_is_predicted=predicted,
            )
        )
    return {
        "__CLASS__": "Adzuna::API::Response::JobSearchResults",
        "count": 312,
        "mean": 145000.0,
        "results": results[:results_per_page],
    }
