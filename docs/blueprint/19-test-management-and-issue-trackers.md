## 19. Test management and issue trackers

Two kinds of tools meet the framework: issue trackers, where bugs live, and test management tools (TMS), where test cases, plans and results live. Each kind gets one port in the kernel and one plugin per tool, so a team keeps the tools it already pays for and deletes the rest.

```python
# packages/qakit/src/qakit/ports/tracking.py (excerpt)
class IssueTracker(Protocol):
    def create_metadata(self, project: str, issue_type: str) -> IssueSchema: ...  # required fields, allowed values
    def find_open(self, signature: str) -> Issue | None: ...
    def create(self, draft: IssueDraft, *, as_user: UserToken | None, idempotency_key: str) -> Issue: ...
    def attach(self, issue: Issue, files: Sequence[Evidence]) -> None: ...
    def comment(self, issue: Issue, body: str) -> None: ...

class TestManagement(Protocol):
    __test__ = False  # keeps pytest from collecting the port as a test class

    def plan(self, plan_id: str) -> list[CaseRef]: ...  # a TMS plan becomes an Allure test plan
    def publish(self, run: RunSummary, results: Iterable[CaseResult]) -> RunLink: ...
    def link_defect(self, case: CaseRef, run: RunLink, issue: Issue) -> None: ...
```

| Tool | Plugin | Port | Sign-in | How results get in | Case key it stores |
| --- | --- | --- | --- | --- | --- |
| Jira Cloud | `tracker-jira` | IssueTracker | OAuth 2.0 (3LO) per user; API token for the service account | – | – |
| Azure Boards | `tracker-azure-boards` | IssueTracker | Microsoft Entra ID OAuth per user; managed identity in CI | – | – |
| Xray | `tms-xray` | TestManagement | Client ID and secret exchanged for a token | JUnit or Xray JSON import creates a Test Execution | Jira issue key of the Test, such as SHOP-123 |
| Zephyr | `tms-zephyr` | TestManagement | API token | JUnit upload to the automation endpoint creates a test cycle | Test case key, such as SHOP-T12 |
| TestRail | `tms-testrail` | TestManagement | User and API key | `trcli parse_junit`, or API v2 `add_results_for_cases` | Case ID, such as C1234 |
| Azure Test Plans | `tms-azure-test-plans` | TestManagement | Entra ID or managed identity | Test Runs REST API | Test case work item ID |
| Qase | `tms-qase` | TestManagement | API token | The qase-pytest reporter | Case ID |
| Allure TestOps | `allure-testops` | TestManagement | API token | `allurectl` uploads the Allure results | Allure ID |

The `tms` marker carries the case ID from Git, such as `TC-SHOP-142-01`. When a plugin mirrors a case, it writes its own tool's key into the case's front matter, so tests never hard-code a vendor key; teams without the QA pipeline can put the vendor key in the marker directly. The template maintains five adapters: Jira, Azure Boards, Xray, TestRail and Azure Test Plans. Zephyr, Qase, Allure TestOps and any other tool, such as Testmo or PractiTest, are built on request against the port's contract tests, and the `draft_adapter` agent job writes the first version.

**Rules**

- Direction of truth: Git owns the test cases, automated ones as code and manual ones as the QA pipeline's Markdown files (ADR 0009); the TMS mirrors them and owns plans and assignments; manual cases run in the QA Console (section 20), and their results reach the TMS like automated ones. Results flow one way, run to TMS, once per run at `qakit_report_ready`. Plans flow the other way: a TMS plan becomes an Allure test plan that selects the tests (section 14).
- A tool outage never fails a run. Publishing goes through an outbox with retries, and a failed publish shows as a warning in the report.
- Publishing is idempotent: the run ID is the key, so publishing the same run twice updates it instead of duplicating it.
- Required fields come from the tracker's own create metadata (Jira's per-project, per-issue-type create metadata; Azure Boards' work item type fields), cached for an hour, so a bug form shows exactly what that project demands.
- Before anything is filed, `qakit.defects` looks for an open issue with the failure's signature (section 15) and offers to add an occurrence instead, so one cause that fails many tests gets one bug. It is the only code that files bugs: the QA Console, the QA pipeline, the triage skill and the MCP server all call it, and by default it files as a service account that records the reviewer (section 20).
- A filed bug is linked back three ways: an issue link and a known-issue entry in Allure (the next run sorts that failure as known), the defect field of the TMS result, and the console's audit log.

```yaml
# config/issue-routing.yaml: the first matching rule wins
defaults:
  tracker: jira
  issue_type: Bug
  labels: [found-by-automation]
routes:
  - when: { label: security }        # AI pentest findings and security tests
    project: SEC
    security_level: Restricted
  - when: { feature: Checkout }
    project: SHOP
    components: [Checkout]
  - when: { owner: payments-team }
    tracker: azure-boards
    project: Payments
    area_path: Payments\Web
priority_from_severity: { blocker: Highest, critical: High, normal: Medium, minor: Low }
```
