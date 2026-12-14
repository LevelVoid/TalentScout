"""CLI runner for the Talent Market Scout Agent (with interactive HITL support)."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Literal

import typer
from langgraph.types import Command
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Prompt

from talent_scout import __version__
from talent_scout.config import get_settings
from talent_scout.graph import build_talent_scout_graph
from talent_scout.models.schemas import HiringRequest, MarketBrief

app = typer.Typer(
    name="talent-scout",
    help="Run the Talent Market Scout Agent from the terminal.",
    no_args_is_help=True,
)
console = Console()


@app.command()
def info() -> None:
    """Display active configuration and API budget settings."""
    settings = get_settings()
    console.print(
        Panel.fit(
            f"[bold]Talent Market Scout Agent[/bold] v{__version__}\n"
            f"Vertex AI Model : {settings.vertex_model} (batch: {settings.vertex_batch_model})\n"
            f"Adzuna Mock Mode: {settings.adzuna_mock_mode}\n"
            f"Max Calls / Run : {settings.adzuna_max_calls_per_run} "
            f"({settings.adzuna_results_per_page} postings/page)",
            title="Configuration",
            border_style="blue",
        )
    )


@app.command()
def run(
    role: str = typer.Option(..., "--role", "-r", help="Target role or job title"),
    location: str = typer.Option(..., "--location", "-l", help="Target city, state, or country"),
    seniority: str | None = typer.Option(None, "--seniority", "-s", help="Optional seniority level"),
    work_mode: Literal["any", "remote", "hybrid", "on-site"] = typer.Option(
        "any", "--work-mode", help="Work arrangement preference"
    ),
    currency: str | None = typer.Option(None, "--currency", "-c", help="Preferred currency (e.g., USD, INR)"),
    approve_plan: bool = typer.Option(
        False, "--approve-plan", help="Pause to approve or edit the search plan before fetching"
    ),
    save_dir: Path | None = typer.Option(
        None, "--save-dir", help="Optional directory to save brief.json and brief.md"
    ),
) -> None:
    """Run the Talent Market Scout Agent interactively in the terminal."""
    graph = build_talent_scout_graph()
    thread_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}

    req = HiringRequest(
        role=role,
        location=location,
        seniority=seniority,
        work_mode=work_mode,
        currency=currency,
        approve_search_plan=approve_plan,
    )

    console.print(f"\n[bold]Starting Talent Market Scout[/bold] (thread: {thread_id[:8]})")
    result = graph.invoke({"request": req}, config=config)

    while "__interrupt__" in result:
        payload = result["__interrupt__"][0].value
        kind = payload.get("type")

        if kind == "clarification":
            console.print(
                Panel(
                    payload.get("reasoning", "Please clarify a few details before searching."),
                    title="Clarification Needed (HITL Pause)",
                    border_style="yellow",
                )
            )
            answers: dict[str, str] = {}
            for q in payload.get("questions", []):
                suggestions = q.get("suggestions") or []
                hint = f" [dim](e.g. {', '.join(suggestions)})[/dim]" if suggestions else ""
                console.print(f"[bold]{q['question']}[/bold]{hint}")
                answers[q["id"]] = Prompt.ask("  Answer").strip()
            result = graph.invoke(Command(resume=answers), config=config)

        elif kind == "search_plan_approval":
            plan = payload.get("search_plan", {})
            console.print(
                Panel(
                    json.dumps(plan, indent=2),
                    title="Approve Search Plan (HITL Pause)",
                    border_style="cyan",
                )
            )
            override_query = Prompt.ask(
                "Press Enter to approve primary_query or type an override",
                default=str(plan.get("primary_query", "")),
            )
            result = graph.invoke(
                Command(resume={"primary_query": override_query}),
                config=config,
            )
        else:
            break

    brief: MarketBrief = result["market_brief"]
    md_text: str = result["market_brief_markdown"]
    console.print("\n")
    console.print(Markdown(md_text))

    if save_dir is not None:
        save_dir.mkdir(parents=True, exist_ok=True)
        (save_dir / "brief.json").write_text(brief.model_dump_json(indent=2), encoding="utf-8")
        (save_dir / "brief.md").write_text(md_text, encoding="utf-8")
        console.print(f"\n[green]Saved JSON and Markdown brief to {save_dir}[/green]")


@app.command()
def serve(
    host: str = typer.Option("0.0.0.0", help="Host interface to bind"),
    port: int = typer.Option(8080, help="Port to listen on"),
    reload: bool = typer.Option(False, help="Enable auto-reload for local development"),
) -> None:
    """Start the FastAPI web server."""
    import uvicorn

    uvicorn.run("talent_scout.api.app:app", host=host, port=port, reload=reload)


if __name__ == "__main__":
    app()
