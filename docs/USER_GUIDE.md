# Oreta user guide

**For:** cybersecurity analysts, IT managers and security professionals who want to understand the results of a Microsoft Zero Trust Assessment. No programming knowledge is needed, apart from two commands that start Oreta.

---

## 1. What Oreta does

You run the **Microsoft Zero Trust Assessment** (ZTA) against a Microsoft 365 / Entra ID tenant. It produces an export (a `.zip` file). Oreta reads that export and tells you:

- what was checked, and what could **not** be checked;
- which security controls deviate from a recommended baseline;
- which findings matter most, and why;
- what evidence supports each finding;
- what Microsoft recommends doing about it;
- what the results cannot tell you.

Oreta works **offline**. It never connects to your tenant, never changes anything, and never sends data anywhere.

## 2. Starting Oreta

Someone with the Oreta installation (see [DEVELOPER_GUIDE.md](DEVELOPER_GUIDE.md)) opens PowerShell in the Oreta folder and runs:

```powershell
.venv\Scripts\python -m oreta serve
```

It prints a line such as:

```
Oreta dashboard (this session only): http://127.0.0.1:8765/#session=AbC123...
```

## 3. Accessing the application

- **Open that exact link**, including the `#session=…` part, in a current browser (Edge or Chrome). The session part is your access key for this session.
- If you open the plain address without it, Oreta shows "No session".
- A new link is created each time Oreta starts. Old links stop working.
- Oreta only works on this computer (`127.0.0.1`). Do not try to reach it from another machine.
- Keep the PowerShell window open while you use Oreta. Closing it stops Oreta.

The left-hand menu has four items:

| Menu item | Use it to |
|---|---|
| **Dashboard** | see the current assessment at a glance and what to do next |
| **Assessments** | see every assessment stored on this computer and open one |
| **New assessment** | upload a new ZTA export |
| **Reports** | download the assessment report and data exports |

Below the menu, *Current assessment* shows which assessment you are viewing, with links to its results and its technical details.

## 4. Creating a new assessment

Choose **New assessment**. The page has three steps.

1. **Name the assessment.**
   - *Organisation name*: your own label, for example `Contoso`.
   - *Assessment name*: for example `Q1 2027 baseline`.
   - Use 1–64 letters, digits, spaces, dots, dashes or underscores, starting with a letter or digit.
   - Each assessment name holds exactly one export. To analyse a different export, use a new assessment name.
2. **Classify the data.** Choose one:
   - *Test tenant*: an authorised test or lab tenant;
   - *Synthetic*: generated, fictitious data;
   - *Customer*: a real organisation's data. You must also enter the **customer authorisation reference**, the data owner's approval reference. It is stored with the assessment and never shown in reports.
3. **Select the ZTA export.** Drag the `.zip` onto the page or choose it (up to 500 MB). If your export is an unzipped folder, zip it first, or ask a technical colleague to run `oreta run --input <folder>`.

Choose **Start assessment**.

## 5. Uploading and understanding validation

While Oreta works, the page shows two stages:

1. **Uploading export…** with a percentage.
2. **Analysing the export…** Oreta checks the archive, reads every result, measures it against the baseline and prioritises findings. Large exports can take a few minutes. Keep the page open.

When it finishes, Oreta opens the results.

If something is wrong, Oreta explains what before anything is processed:

| Message | What to do |
|---|---|
| "Before you start: …" | fill in the missing field or fix the name |
| "This assessment name is already used for a different export…" | choose a new assessment name |
| "The file could not be processed as a Microsoft Zero Trust Assessment export." | check you selected the ZTA `.zip`, not another file. Corrupt, encrypted or oversized archives are also refused, and the reason is shown |
| "The export was rejected during validation…" | the export failed Oreta's integrity checks. No results are shown for it. Contact the person who maintains Oreta |
| "Your session has expired…" | restart Oreta and open the new link |

A failed upload never produces results that look valid. It appears on the Assessments page as **Failed** or **Unsupported format**.

## 6. Understanding the assessment overview

The **Dashboard** and the top of the **Results** page show the *Assessment overview*:

| Item | Meaning |
|---|---|
| Organisation, Assessment | the names you entered |
| Assessment date | when the Zero Trust Assessment was run |
| ZTA version | the version of Microsoft's assessment tool |
| Data classification | Test tenant, Synthetic or Customer |
| Controls in the baseline | the security controls Oreta measures (69), and how many ZTA checks ran |
| Controls evaluated | controls with decisive evidence (a confirmed deviation or compliance) |
| Confirmed deviations | controls the export shows are not configured as expected; *unconfirmed* deviations are counted separately |
| Not assessed | controls the export could not evidence (not run, unable to determine, access limited). **This is not a pass.** |

> Oreta does **not** give an overall security score. Coverage tells you how much the export could see, which is not the same as how secure the tenant is.

**What was checked, by Zero Trust pillar** shows the controls in each pillar (Identity, Devices, Network, Infrastructure, Data, Security Operations, AI) as a coloured bar:

- red: confirmed deviation; orange: unconfirmed deviation, unable to determine, or access limited;
- grey: not assessed (**not** a pass); light grey: not applicable;
- green: compliant (lighter green: compliant on partial evidence or unproven).

Infrastructure has no baseline controls yet, and AI is deferred. Both are shown so you know they were not assessed. Select a pillar to see its controls.

## 7. Reading findings

A **finding** is a confirmed deviation from the baseline. When several controls deviate on the *same configuration object* (for example, the tenant authorisation policy), they are combined into one finding, because they are fixed in one place.

On the **Results** page, under *Security findings*:

| Group | What it contains |
|---|---|
| **Priority findings** | the most important confirmed deviations, most important first ("Priority finding 1", "2", …). At most ten; if fewer qualify, the list is not padded |
| **Mandatory / Recommended / Advanced control deviations** | further confirmed deviations, grouped by how fundamental the control is |
| **Unconfirmed deviations (weak evidence)** | deviations that rest only on weak evidence. They are **not** presented as confirmed security failures |

Each finding card shows the title, the control tier, the affected controls, what was found, why it matters, and **View details**.

The order comes from Oreta's assessment engine, which weighs Microsoft's own risk rating, how fundamental the control is, and how fully it deviates, and lowers findings whose evidence is weak or whose licence is uncertain. You do not need to know the calculation. It is documented for reviewers in [SCORING_AND_PRIORITISATION.md](SCORING_AND_PRIORITISATION.md).

## 8. Reviewing evidence

Open a finding (**View details**). The page answers five questions:

1. **What is the issue?** The expected state, what the ZTA actually found (with the ZTA test number), and the control's result.
2. **Why does it matter?** The purpose of the control. This describes the risk the control addresses. It does **not** mean a compromise or exposure was observed: the assessment shows configuration only.
3. **What evidence supports it?** The ZTA checks behind the finding, with:
   - *ZTA result*: Passed, Failed, Skipped, …;
   - *Outcome*: Deviation, Compliant, Unable to determine, …;
   - *What the result proves*: for example "Reflects real configuration", "Passed only because nothing was in scope", "Access refused or throttled";
   - *Observed*: the result line from the assessment, with tenant identifiers redacted.
4. **What should be done?** See §9.
5. **What are the limitations?** See §10.

To browse all controls, use **Controls and evidence** on the Results page. Filter by pillar and result, and select any control to see its evidence.

## 9. Understanding recommendations

Recommendations are Microsoft's own remediation guidance, taken from the assessment export:

- numbered **steps**, with **Microsoft Learn ↗** links;
- **Where to configure**: links to the relevant admin portal settings page;
- **Licence** prerequisites as labelled by the ZTA;
- **ZTA user impact and effort** labels, to help you plan. They do not affect priority.

The **Recommended actions** section on the Results page lists the steps for every priority finding in order. When several controls share one configuration object, change those settings together.

## 10. Understanding limitations

Always read **Assessment limitations** before relying on the results. Typical items:

| Limitation | Meaning |
|---|---|
| *N of 69 controls could not be assessed* | the export had no decisive evidence for them, usually licensing or services that were not connected. They are not passes |
| *Licence limitations* | ZTA skipped checks because the tenant is not licensed for them. Licence status is inferred from the ZTA, not confirmed |
| *Services not connected* | some services were not connected when the ZTA ran |
| *Access-limited evidence* / *Retrieval errors* | the ZTA was refused, throttled or failed when reading some settings. Those results count as "unable to determine" |
| *Compatibility warnings* | the export differs from the supported format in places |
| *Redaction is not complete* | names of groups or devices written as plain text in results may still appear. **Review before sharing** |
| *Unconfirmed deviation(s)* | some deviations rest only on weak evidence |
| *Test tenant / Synthetic data* | not a customer deliverable |

The Results page also has **How to assess the controls that could not be assessed**, which lists the ZTA's own reasons per control. Use it to plan a more complete assessment, for example with more permissions or licences.

## 11. Generating reports

Choose **Reports**, select the assessment, and choose **Generate Assessment Report**. Oreta builds the report from the assessment's redacted results and you receive `assessment_report.docx` (Word), containing:

1. **Executive summary**: how many settings were checked, how many failed and at which Microsoft risk level, and the most important actions.
2. **Findings at a glance**: one table row per failed ZTA check, with its risk level, recommendation, user impact and priority.
3. **Detailed findings**: for each ZTA check:
   - a fact table: the ZTA check name and ID, **risk level** (Microsoft's rating), **recommendation** (Required, Recommended or Optional), **user impact of the fix** (Microsoft's rating of how noticeable the change is for users), implementation effort, licence required, area;
   - what the assessment found, why it matters (Microsoft's own description), the target configuration;
   - **remediation**: Microsoft's numbered steps with Microsoft Learn links, where to configure it, and related findings to fix together.
4. **Results needing confirmation**: failed checks resting on weak evidence.
5. **What could not be assessed**: reasons and coverage by Zero Trust area.
6. **About this report**: scope, sources, redaction and method status.

The report shows no internal control identifiers and no scoring values. "Who is affected": the assessment rates how noticeable each fix is for users, and the "What the assessment found" line states the scope ZTA reported (for example a number of users). It does not list individual people; names are redacted.

To create a PDF, open it in Word and choose *Save as PDF*. The exports list also contains `executive_report.docx`, the version stored when the analysis ran. For assessments analysed before 2 December 2026 it uses the earlier layout.

**Before sharing:** check the data classification on the first page, and read the redaction statement. If it says redaction is not complete, review the report text.

*Machine-readable exports* (CSV, Excel, JSON) are listed beside the report for analysts and other tools. They include the full prioritisation detail. Spreadsheet cells that could run as formulas are written as plain text.

## 12. Technical details (optional)

Each assessment has a **Technical details** area (from the Results page or the sidebar) for analysts who want the engine's internal detail: the full ranking (both views), correlation groups with log evidence, evidence-quality rules, the baseline by sub-area, coverage ratios, every ZTA test and run information. Normal use does not require it.

## 13. Troubleshooting

| Symptom | What to do |
|---|---|
| "No session…" | open the full link printed by `oreta serve`, including `#session=` |
| "Oreta is not reachable or the session has expired" | Oreta was stopped or restarted. Start it again and open the new link |
| Blank page | the dashboard has not been built. Ask your technical contact to run the dashboard build ([DEVELOPER_GUIDE.md](DEVELOPER_GUIDE.md)) |
| Upload refused: name already used | use a new assessment name; each name holds one export |
| Upload refused: workspace busy | another upload for the same assessment is still running. Wait, then refresh *Assessments* |
| Assessment shows **Failed** | the export was rejected or failed validation. Re-run it from the command line to see the full reason |
| Assessment shows **Unsupported format** | the export's format is not supported by this version of Oreta |
| Download fails | check Oreta is still running |
| Results look incomplete | read *Assessment limitations*. Many controls cannot be assessed on unlicensed or partially connected tenants |
