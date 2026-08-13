"""
flow.py

Thin orchestration layer. GitHubCrew does all the heavy
lifting — MCPServerStdio lifecycle, tool injection, task
execution. flow.py just kicks it off and handles state.

Tomorrow adding Jira:
  from crew_jira import JiraCrew

  @listen(github_step)
  def jira_step(self):
      result = JiraCrew().crew().kickoff(inputs={...})
      self.state.jira_report = str(result)

  crew_github.py and config/ are never touched.
"""
import os
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(override=True)

from crewai.flow.flow import Flow, start
from pydantic import BaseModel
from crew_github import GitHubCrew


# ── Flow State ────────────────────────────────────────────────────────────────
# Carries data between steps.
# Right now only one step so state is simple.
# Tomorrow add: jira_report: str = ""

class MCPState(BaseModel):
    github_owner:  str = ""
    github_repo:   str = ""
    github_report: str = ""


# ── Flow ──────────────────────────────────────────────────────────────────────

class MCPFlow(Flow[MCPState]):

    @start()
    def github_step(self) -> None:
        """
        Kicks off GitHubCrew.
        MCPServerStdio starts Docker subprocess automatically
        when crew.kickoff() is called.
        Docker subprocess stops automatically when kickoff() returns.
        No manual with-block. No tool injection. @CrewBase handles it.
        """
        self.state.github_owner = os.environ["GITHUB_OWNER"]
        self.state.github_repo  = os.environ["GITHUB_REPO"]

        print(f"\n[MCPFlow] Starting GitHub analysis")
        print(f"[MCPFlow] Repo: {self.state.github_owner}/{self.state.github_repo}\n")

        result = GitHubCrew().crew().kickoff(inputs={
            "github_owner": self.state.github_owner,
            "github_repo":  self.state.github_repo,
        })

        self.state.github_report = str(result)

        print(f"\n[MCPFlow] GitHub analysis complete")
        print(f"[MCPFlow] Report saved to output/github_report.md\n")