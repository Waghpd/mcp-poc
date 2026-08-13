"""
main.py

Entry point for: crewai run
pyproject.toml maps: run_crew = "main:run"
"""
from dotenv import load_dotenv
load_dotenv(override=True)

from flow import MCPFlow


def run() -> None:
    flow = MCPFlow()
    flow.kickoff()


if __name__ == "__main__":
    run()