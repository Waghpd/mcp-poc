"""
crew_github.py

This is the @CrewBase class for the GitHub MCP crew.
It reads config/agents.yaml and config/tasks.yaml.
MCPServerStdio starts the GitHub MCP server via npx and
exposes all its tools to the github_analyst agent.

Why npx instead of Docker?
  Docker Desktop on Windows runs through WSL2 with no native docker.exe
  visible to Python subprocesses. npx is a standard Node.js tool that
  IS findable at C:\\Program Files\\nodejs\\npx.cmd and works correctly
  when launched as a subprocess from the venv.

Why @CrewBase instead of load_crew()?
  MCPServerStdio lifecycle (start/stop npx subprocess) is managed
  automatically by @CrewBase. With load_crew() + jsonc we would need
  MCPServerAdapter which is deprecated in 1.15.x.

KEY LEARNINGS from this debug session (v8.2):
  1. Agent field is 'mcps', NOT 'mcp_servers'
       Agent(mcps=[...])       <- correct
       Agent(mcp_servers=[...]) <- silently ignored by Pydantic
  2. Class-level mcp_servers attribute does NOT inject tools into agents.
     mcps must be passed directly to Agent().
  3. MCPServerStdio command must be findable by Python subprocess.
     'docker' works in PowerShell but not in the venv subprocess on Windows.
     'npx' at its full path works correctly.
  4. todos_count=0 means agent made ZERO tool calls — always caused by
     tools not being bound to the agent at all.

Adding Jira tomorrow:
  Create crew_jira.py with its own @CrewBase class.
  This file is never touched again.
"""
import os
from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task
from crewai.mcp import MCPServerStdio


@CrewBase
class GitHubCrew:
    """
    GitHub repository intelligence crew.

    @CrewBase does three things automatically:
      1. Reads agents_config yaml and tasks_config yaml
      2. Wires @agent and @task methods into crew.agents
         and crew.tasks lists
      3. Manages MCPServerStdio lifecycle — starts npx subprocess
         before first tool call, stops it after kickoff completes

    Tool binding pattern confirmed working in crewAI 1.15.15:
      - MCPServerStdio instance created in _github_mcp_server()
      - Passed to Agent via mcps=[...] (NOT mcp_servers=[...])
      - crewAI crew._add_mcp_tools() then injects tools at task runtime
    """

    # These two lines tell @CrewBase where your yaml files are.
    # Paths are relative to crew_github.py location.
    agents_config = "config/agents.yaml"
    tasks_config  = "config/tasks.yaml"

    # ── MCP Server Factory ────────────────────────────────────────────────
    #
    # Returns a fresh MCPServerStdio instance configured for GitHub.
    # Called once inside github_analyst() — one npx process per crew run.
    #
    # Why npx instead of docker?
    #   Docker Desktop on Windows uses WSL2 — there is no docker.exe
    #   visible to Python subprocess on the Windows side.
    #   npx is at C:\Program Files\nodejs\npx.cmd and works correctly.
    #
    # command="npx" works because npx.cmd is on the system PATH and
    # Python subprocess can find it via os.environ["PATH"].
    #
    # args breakdown:
    #   -y  = auto-install without prompting (downloads on first run,
    #         cached in npm cache for subsequent runs)
    #   @modelcontextprotocol/server-github = official GitHub MCP server
    #     published by the MCP team, same tool surface as the Docker image
    #
    # env:
    #   GITHUB_PERSONAL_ACCESS_TOKEN — required by the MCP server to
    #     authenticate GitHub API calls. Passed explicitly because the
    #     subprocess environment may not inherit all parent env vars.
    #   PATH — passed explicitly so npx can find node, git, and other
    #     tools it needs during package installation on first run.
    #
    # cache_tools_list=True:
    #   On first call, MCP server returns a list of 40+ available tools.
    #   cache=True stores that list so subsequent agent calls do not
    #   re-query it. Always set this — saves tokens and time.

    def _github_mcp_server(self) -> MCPServerStdio:
        return MCPServerStdio(
            command="npx",
            args=[
                "-y",
                "@modelcontextprotocol/server-github",
            ],
            env={
                "GITHUB_PERSONAL_ACCESS_TOKEN": os.environ.get("GITHUB_PERSONAL_ACCESS_TOKEN", ""),
                "PATH": os.environ.get("PATH", ""),
            },
            cache_tools_list=True,
        )

    # ── Agents ────────────────────────────────────────────────────────────

    @agent
    def github_analyst(self) -> Agent:
        """
        GitHub analyst agent — gets all GitHub MCP tools via mcps=[...].

        CRITICAL PATTERN (confirmed via crewai 1.15.15 source inspection):
          - Agent field name is 'mcps', NOT 'mcp_servers'
          - Pydantic silently drops unknown fields — mcp_servers=[...]
            was accepted without error but never bound any tools
          - mcps=[...] is the correct field; crewAI crew._add_mcp_tools()
            reads this field and injects tools at task execution time

        Tools available (40+ from GitHub MCP server):
          get_repository, list_issues, list_pull_requests,
          list_commits, search_code, list_branches, get_file_contents,
          create_issue, create_pull_request, list_releases and more.
        """
        return Agent(
            config=self.agents_config["github_analyst"],
            mcps=[self._github_mcp_server()],   # <-- 'mcps', not 'mcp_servers'
            verbose=True,
        )

    @agent
    def reporter(self) -> Agent:
        """
        Reporter agent — synthesis only, no MCP tools.

        No mcps, no tools. This is intentional and important:
          - Reporter receives task outputs from fetch_* tasks via context
          - It synthesises those outputs into a structured report
          - Giving reporter MCP access causes unnecessary API calls
            and inflates cost with no benefit
        """
        return Agent(
            config=self.agents_config["reporter"],
            verbose=True,
        )

    # ── Tasks ─────────────────────────────────────────────────────────────
    #
    # Task execution order = order @task methods appear in this file.
    # fetch_repo_data -> fetch_issues -> fetch_prs -> generate_report
    #
    # All task config (description, expected_output, agent, context,
    # output_file) lives in config/tasks.yaml — not here.

    @task
    def fetch_repo_data(self) -> Task:
        return Task(config=self.tasks_config["fetch_repo_data"])

    @task
    def fetch_issues(self) -> Task:
        return Task(config=self.tasks_config["fetch_issues"])

    @task
    def fetch_prs(self) -> Task:
        return Task(config=self.tasks_config["fetch_prs"])

    @task
    def generate_report(self) -> Task:
        return Task(config=self.tasks_config["generate_report"])

    # ── Crew ──────────────────────────────────────────────────────────────

    @crew
    def crew(self) -> Crew:
        """
        self.agents and self.tasks are auto-populated by @CrewBase
        from all @agent and @task decorated methods above.

        Order of tasks in self.tasks matches the order the @task methods
        are defined in this file — top to bottom:
          fetch_repo_data -> fetch_issues -> fetch_prs -> generate_report

        Process.sequential: each task waits for the previous to complete.
        The reporter task receives outputs from all fetch_* tasks via
        context: [fetch_repo_data, fetch_issues, fetch_prs] in tasks.yaml.
        """
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )