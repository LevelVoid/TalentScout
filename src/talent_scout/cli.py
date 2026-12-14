"""CLI runner for the Talent Market Scout Agent."""

import typer
from rich.console import Console
from rich.panel import Panel

from talent_scout import __version__
from talent_scout.config import get_settings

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
