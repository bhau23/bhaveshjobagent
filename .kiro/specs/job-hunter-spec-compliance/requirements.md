# Requirements Document

## Introduction

This spec defines the authoritative, testable behavior that the existing AI Job Hunter Agent implementation at `d:\bhaveshjobagent\` MUST exhibit in order to be compliant with the original build specification. The deliverable of this spec is a requirements set that doubles as an audit checklist: every acceptance criterion is phrased so that it can be evaluated against the current code (six agents plus cross-cutting concerns) and used to drive remediation work where the code falls short.

The system under audit is a Windows-compatible Python multi-agent pipeline that runs daily, discovers GenAI/ML engineering jobs from multiple sources, scores them against Bhavesh Kanoje's profile using two Gemini models, drafts personalized cold-outreach content, and reports results to Google Sheets and Telegram. The spec also captures the user's profile, target profile, scoring rubric, target company list, and filter rules as explicit, testable ground-truth requirements that the implementation must conform to.

Out of scope for this spec: redesign of the architecture, adding new agents, changing data sinks (Sheets/Telegram), or replacing the LLM provider.

## Glossary

- **Pipeline**: The end-to-end six-agent orchestration in `main.py` that runs Scout → Parser → Matcher → Enricher → Writer → Notifier exactly once per invocation.
- **Scout**: Agent 1, implemented in `agents/scout.py`. Discovers raw jobs from external sources in parallel.
- **Parser**: Agent 2, implemented in `agents/parser.py`. Normalizes, deduplicates, and applies cheap rule-based filters.
- **Matcher**: Agent 3, implemented in `agents/matcher.py`. Uses Gemini Flash to assign a 0–100 fit score per job.
- **Enricher**: Agent 4, implemented in `agents/enricher.py`. Optionally finds HR/recruiter emails via Hunter.io.
- **Writer**: Agent 5, implemented in `agents/writer.py`. Uses Gemini Pro to generate cold emails and outreach content.
- **Notifier**: Agent 6, implemented in `agents/notifier.py`. Writes results to Google Sheets and sends a Telegram summary.
- **RawJob**: Pydantic model representing an unprocessed job from any source (`models/schemas.py`).
- **ParsedJob**: Pydantic model representing a normalized, filtered, deduplicated job.
- **ScoredJob**: Pydantic model pairing a `ParsedJob` with its `MatchResult`.
- **EnrichedJob**: Pydantic model adding optional HR email data to a `ScoredJob`.
- **FinalJob**: Pydantic model adding an optional `EmailDraft` to an `EnrichedJob`.
- **MatchResult**: LLM-produced 0–100 score with sub-scores, key match points, concerns, and verdict.
- **Verdict**: One of `STRONG_FIT`, `GOOD_FIT`, `STRETCH`, `WEAK_FIT`, `AVOID`.
- **ATS**: Applicant Tracking System. The Pipeline supports Greenhouse, Lever, and Ashby public APIs.
- **ATS_Cache**: The file `data/ats_cache.json` mapping each company slug to its resolved ATS (`greenhouse`, `lever`, `ashby`, or `none`).
- **Target_Companies**: The 50-entry company list in `config/target_companies.json` that Scout monitors.
- **Resume_Profile**: The candidate ground truth in `config/resume_profile.json`.
- **Blocklist**: The set of services/IT-services companies in `BLOCKED_COMPANIES` (`config/settings.py`).
- **Blocked_Title_Keywords**: The set of seniority keywords in `BLOCKED_TITLE_KEYWORDS` (`config/settings.py`).
- **Blocked_Experience_Phrases**: The set of phrases such as `5+ years` in `BLOCKED_EXPERIENCE_PHRASES` (`config/settings.py`).
- **Blocked_Onsite_Locations**: The set of strings such as `kota`, `raipur` in `BLOCKED_ONSITE_LOCATIONS` (`config/settings.py`).
- **Job_Max_Age_Days**: The integer constant `JOB_MAX_AGE_DAYS = 14` in `config/settings.py`.
- **Match_Score_Threshold**: The integer constant `MATCH_SCORE_THRESHOLD = 70` in `config/settings.py`.
- **Writer_Score_Threshold**: The integer constant `WRITER_SCORE_THRESHOLD = 75` in `config/settings.py`.
- **Max_Jobs_After_Match**: The integer constant `MAX_JOBS_AFTER_MATCH = 15` in `config/settings.py`.
- **Min_Jobs_Per_Day**: The integer constant `MIN_JOBS_PER_DAY = 50` in `config/settings.py`.
- **Matcher_Concurrency**: The integer constant `MATCHER_CONCURRENCY = 3` in `config/settings.py`.
- **LLM_Max_Retries**: The integer constant `LLM_MAX_RETRIES = 3` in `config/settings.py`.
- **Max_Description_Chars**: The integer constant `MAX_DESCRIPTION_CHARS = 2000` in `config/settings.py`.
- **Run_Date**: The local-time calendar date on which `main.py` is invoked, formatted `YYYY-MM-DD`.
- **Daily_Tab**: A worksheet inside the configured Google Sheet whose title equals the Run_Date.
- **Daily_Log_File**: The file `logs/daily_{Run_Date}.log` produced by `main.py`.
- **Backup_File**: The file `data/backup_{Run_Date}.json` produced by Notifier.
- **Feedback_File**: The file `data/feedback.json` containing prior `FeedbackEntry` records.
- **FeedbackEntry**: Pydantic model with `job_id`, `user_marked` (`APPLIED`/`MAYBE`/`REJECTED`), and `notes`.
- **Audit_Suite**: The collection of automated checks (unit + property-based + integration tests) that this spec drives the implementation team to add in order to verify each acceptance criterion below.

## Requirements

### Requirement 1: Resume_Profile Ground Truth

**User Story:** As the candidate, I want my resume profile to be the single authoritative source of truth that all downstream agents read from, so that the pipeline never personalizes outreach using stale or contradictory facts.

#### Acceptance Criteria

1. THE Resume_Profile SHALL exist at the path `config/resume_profile.json` and SHALL be valid JSON parseable by `utils.helpers.load_json_file`.
2. THE Resume_Profile SHALL contain the keys `name`, `current_role`, `current_company`, `total_experience_years`, `current_ctc_lpa`, `target_ctc_lpa_min`, `target_ctc_lpa_max`, `github`, `portfolio`, `skills`, `top_projects`, and `resume_text`.
3. THE Resume_Profile `name` field SHALL equal `"Bhavesh Kanoje"`.
4. THE Resume_Profile `current_company` field SHALL equal `"eQOURSE"` and `current_role` SHALL equal `"AI Engineer"`.
5. THE Resume_Profile `total_experience_years` field SHALL equal `2`.
6. THE Resume_Profile `target_ctc_lpa_min` field SHALL equal `10` and `target_ctc_lpa_max` SHALL equal `18`.
7. THE Resume_Profile `top_projects` array SHALL contain exactly four entries whose `name` values include `"Bhavesh AI"`, `"Smart Parking & Surveillance System"`, `"Anomaly Detection in CCTV"`, and `"Disaster Impact Analyzer"`.
8. THE Resume_Profile `resume_text` field SHALL be a non-empty string of at least 500 characters and SHALL contain the literal substrings `"GenAI"`, `"RAG"`, `"LangChain"`, `"PyTorch"`, and `"YOLO"`.
9. WHEN the Matcher loads the Resume_Profile, THE Matcher SHALL pass the `resume_text` field verbatim into the user prompt sent to Gemini Flash.

### Requirement 2: Target_Companies Ground Truth

**User Story:** As the candidate, I want a curated list of 50 target companies that Scout monitors, so that ATS-based discovery focuses on places I actually want to work.

#### Acceptance Criteria

1. THE Target_Companies file SHALL exist at the path `config/target_companies.json` and SHALL be valid JSON.
2. THE Target_Companies file SHALL contain a top-level `companies` array of exactly 50 entries.
3. FOR EACH entry in the `companies` array, THE entry SHALL contain the keys `name`, `slug`, `ats`, and `category`.
4. FOR EACH entry in the `companies` array, THE `category` field SHALL be one of `"indian_ai_startup"`, `"us_remote"`, or `"gcc"`.
5. FOR EACH entry in the `companies` array, THE `slug` field SHALL contain only lowercase letters, digits, and hyphens (regex `^[a-z0-9-]+$`).
6. THE Target_Companies file SHALL contain at least one entry per category (`indian_ai_startup`, `us_remote`, `gcc`).

### Requirement 3: Configuration and Environment

**User Story:** As an operator, I want all secrets and tunables loaded from a single typed configuration module, so that the pipeline behaves identically across runs and contains no magic numbers.

#### Acceptance Criteria

1. THE module `config/settings.py` SHALL load environment variables exclusively via `python-dotenv` from a `.env` file at the project root.
2. THE module `config/settings.py` SHALL expose string constants `GEMINI_API_KEY`, `GOOGLE_CLOUD_PROJECT`, `SERPAPI_KEY`, `HUNTER_API_KEY`, `SCRAPEGRAPH_API_KEY`, `GOOGLE_SHEETS_CREDENTIALS_PATH`, `GOOGLE_SHEET_ID`, `TELEGRAM_BOT_TOKEN`, and `TELEGRAM_CHAT_ID`.
3. THE module `config/settings.py` SHALL expose integer constants `MIN_JOBS_PER_DAY = 50`, `MAX_JOBS_AFTER_MATCH = 15`, `MATCH_SCORE_THRESHOLD = 70`, `WRITER_SCORE_THRESHOLD = 75`, `MATCHER_CONCURRENCY = 3`, `MAX_DESCRIPTION_CHARS = 2000`, `JOB_MAX_AGE_DAYS = 14`, and `LLM_MAX_RETRIES = 3`.
4. THE module `config/settings.py` SHALL expose list constants `BLOCKED_COMPANIES`, `BLOCKED_TITLE_KEYWORDS`, `BLOCKED_EXPERIENCE_PHRASES`, `BLOCKED_ONSITE_LOCATIONS`, and `TARGET_ROLES`.
5. THE `BLOCKED_COMPANIES` list SHALL contain at least the lowercase entries `tcs`, `infosys`, `wipro`, `cognizant`, `capgemini`, `accenture`, `hcl`, `tech mahindra`, `ltimindtree`, and `mphasis`.
6. THE `BLOCKED_TITLE_KEYWORDS` list SHALL contain at least the lowercase entries `senior`, `staff`, `principal`, `lead`, `manager`, and `architect`.
7. THE `BLOCKED_EXPERIENCE_PHRASES` list SHALL contain at least one phrase matching each of `5+ years`, `7+ years`, and `10+ years`.
8. THE `BLOCKED_ONSITE_LOCATIONS` list SHALL contain at least the lowercase entries `kota` and `raipur`.
9. WHEN `config/settings.py` is imported, THE module SHALL create the `data/` and `logs/` directories if they do not already exist.
10. NO Python module under `agents/`, `utils/`, `models/`, `scripts/`, `main.py`, or `test_run.py` SHALL contain a numeric literal that duplicates a constant defined in `config/settings.py` (no magic numbers).

### Requirement 4: Scout Agent — Source Coverage

**User Story:** As the candidate, I want Scout to discover at least 50 raw jobs per day across five distinct sources in parallel, so that the daily pipeline has sufficient volume.

#### Acceptance Criteria

1. THE Scout SHALL discover jobs from all five of: SerpAPI Google Jobs, Greenhouse public API, Lever public API, Ashby public API, and RemoteOK API.
2. THE Scout SHALL execute all source queries concurrently using `aiohttp` and `asyncio.gather`.
3. WHEN any single Scout source raises an exception, THE Scout SHALL log the error and SHALL continue executing the remaining sources without aborting.
4. THE Scout SHALL return a `list[RawJob]` whose elements collectively reference all five `JobSource` enum values when each source returns at least one job.
5. WHEN the Pipeline run produces fewer than `MIN_JOBS_PER_DAY` raw jobs, THE Notifier SHALL include the literal text `"Low job volume"` in the Telegram summary.
6. FOR EACH `RawJob` returned, THE Scout SHALL set the `source` field to a value from the `JobSource` enum.

### Requirement 5: Scout Agent — ATS Fallback and Caching

**User Story:** As an operator, I want Scout to try Greenhouse, then Lever, then Ashby for each target company and cache the resolved ATS, so that subsequent runs avoid wasted requests.

#### Acceptance Criteria

1. WHEN Scout queries a target company whose slug is not present in the ATS_Cache, THE Scout SHALL attempt Greenhouse first, then Lever, then Ashby, in that strict order.
2. WHEN Scout receives a non-empty job list from one of the three ATS providers for a company, THE Scout SHALL stop trying further ATS providers for that company within the same run.
3. WHEN Scout resolves a company's ATS, THE Scout SHALL persist the mapping `{slug: "greenhouse"|"lever"|"ashby"}` to the ATS_Cache file `data/ats_cache.json`.
4. WHEN Scout finds no jobs for a company across all three ATS providers, THE Scout SHALL persist the mapping `{slug: "none"}` to the ATS_Cache file.
5. WHEN Scout queries a target company whose slug has a cached ATS value other than `"none"`, THE Scout SHALL call only the cached ATS provider for that company.
6. THE ATS_Cache file SHALL be valid JSON parseable by `utils.helpers.load_json_file`.
7. FOR ALL target companies in `config/target_companies.json`, AFTER Scout has run at least once, THE ATS_Cache SHALL contain an entry for that company's slug (round-trip property: every input slug is present in cache after one run).

### Requirement 6: Parser Agent — Normalization

**User Story:** As a downstream consumer, I want every raw job normalized into a typed `ParsedJob` with a stable id, so that deduplication and filtering operate on consistent data.

#### Acceptance Criteria

1. FOR EACH `RawJob` it processes, THE Parser SHALL emit at most one `ParsedJob`.
2. THE Parser SHALL set `ParsedJob.id` to a deterministic 16-character hex string derived from `sha256(company_lower + "|" + title_lower + "|" + location_lower)`.
3. FOR ALL pairs of `RawJob` instances `a` and `b` where `a.company.lower().strip() == b.company.lower().strip()` AND `a.title.lower().strip() == b.title.lower().strip()` AND `a.location.lower().strip() == b.location.lower().strip()`, THE Parser SHALL produce `ParsedJob` instances with identical `id` values (id stability property).
4. THE Parser SHALL strip HTML tags and collapse whitespace in `description` before storing it in the `ParsedJob`.
5. THE Parser SHALL truncate `ParsedJob.description` to at most `MAX_DESCRIPTION_CHARS` characters.
6. FOR ALL emitted `ParsedJob` instances, THE Parser SHALL guarantee `len(parsed_job.description) <= MAX_DESCRIPTION_CHARS` (length invariant property).
7. THE Parser SHALL normalize `posted_date` into ISO 8601 `YYYY-MM-DD` format using `utils.helpers.normalize_date`, or SHALL set it to the empty string if no supported format matches.
8. THE Parser SHALL classify `remote_type` into one of `RemoteType.REMOTE`, `RemoteType.HYBRID`, `RemoteType.ONSITE`, or `RemoteType.UNKNOWN` based on location and description text.

### Requirement 7: Parser Agent — Deduplication

**User Story:** As the candidate, I want duplicate jobs removed before scoring, so that I never see the same role twice and don't waste LLM credits.

#### Acceptance Criteria

1. THE Parser SHALL remove duplicate `ParsedJob` instances such that the emitted list contains no two entries with identical `id` values.
2. WHEN deduplicating, THE Parser SHALL preserve the first occurrence of each `id` in input order.
3. FOR ALL input lists of `RawJob` instances, THE size of the deduplicated `ParsedJob` list SHALL be less than or equal to the size of the input list (size monotonicity property).
4. WHEN the Parser is invoked twice on identical input, THE second invocation SHALL produce a list equal in length and `id` ordering to the first invocation (idempotence-of-output property).

### Requirement 8: Parser Agent — Cheap Filter Rules

**User Story:** As the candidate, I want rule-based filters applied before any LLM call, so that obvious mismatches and policy-violating roles never reach the Matcher.

#### Acceptance Criteria

1. IF a `ParsedJob.company` (case-insensitive) contains any string from `BLOCKED_COMPANIES`, THEN THE Parser SHALL drop the job.
2. IF a `ParsedJob.title` (case-insensitive) contains any keyword from `BLOCKED_TITLE_KEYWORDS`, THEN THE Parser SHALL drop the job.
3. IF a `ParsedJob.description` (case-insensitive) contains any phrase from `BLOCKED_EXPERIENCE_PHRASES`, THEN THE Parser SHALL drop the job.
4. IF a `ParsedJob.remote_type` is `RemoteType.ONSITE` AND `ParsedJob.location` (case-insensitive) contains any string from `BLOCKED_ONSITE_LOCATIONS`, THEN THE Parser SHALL drop the job.
5. IF a `ParsedJob.posted_date` is parseable AND `Run_Date − posted_date > JOB_MAX_AGE_DAYS days`, THEN THE Parser SHALL drop the job.
6. IF a `ParsedJob.title` is empty after stripping whitespace, THEN THE Parser SHALL drop the job.
7. FOR ALL `ParsedJob` instances emitted by the Parser, THE Parser SHALL guarantee none of conditions in 8.1 through 8.6 hold (filter correctness property — testable by generating arbitrary `RawJob` inputs and asserting no kept job violates any rule).
8. WHEN the Parser drops a job, THE Parser SHALL log the drop with a categorized reason at DEBUG level and SHALL increment a per-category counter logged at INFO level at run end.

### Requirement 9: Matcher Agent — Scoring Rubric

**User Story:** As the candidate, I want each job scored on a 100-point rubric matching my profile, so that I can prioritize the highest-fit roles.

#### Acceptance Criteria

1. THE Matcher SHALL send each `ParsedJob` to Gemini Flash via `utils.llm.call_gemini_flash` with a system prompt that requests JSON output and no markdown.
2. THE Matcher prompt SHALL include the rubric weights: Skills 40, Experience 25, Location 15, Salary 10, Company quality 10.
3. THE Matcher SHALL parse the LLM JSON response into a `MatchResult` containing the integer fields `score`, `skills_match`, `experience_fit`, `location_fit`, `salary_signal`, `company_quality`, and the list fields `key_match_points` and `concerns`, and the enum field `verdict`.
4. THE Matcher SHALL clamp `score` into `[0, 100]`, `skills_match` into `[0, 40]`, `experience_fit` into `[0, 25]`, `location_fit` into `[0, 15]`, `salary_signal` into `[0, 10]`, and `company_quality` into `[0, 10]`.
5. FOR ALL `MatchResult` instances emitted by the Matcher, THE following invariant SHALL hold: `0 <= score <= 100` AND `0 <= skills_match <= 40` AND `0 <= experience_fit <= 25` AND `0 <= location_fit <= 15` AND `0 <= salary_signal <= 10` AND `0 <= company_quality <= 10` (range invariant property).
6. THE Matcher SHALL coerce any unrecognized verdict string into `Verdict.WEAK_FIT`.
7. FOR ALL `MatchResult` instances, THE `verdict` field SHALL be a member of the `Verdict` enum (verdict-domain invariant property).
8. THE Matcher SHALL truncate `key_match_points` to at most three entries and `concerns` to at most two entries.

### Requirement 10: Matcher Agent — Throughput, Threshold, and Capping

**User Story:** As an operator, I want the Matcher to respect Gemini Flash rate limits, drop low-scoring jobs, and cap output at 15 per day, so that the pipeline stays within free-tier quota and produces a focused shortlist.

#### Acceptance Criteria

1. THE Matcher SHALL execute LLM calls with a maximum concurrency of `MATCHER_CONCURRENCY` using `concurrent.futures.ThreadPoolExecutor`.
2. THE Matcher SHALL apply a per-minute rate limiter of at most 15 requests using `utils.llm.RateLimiter`.
3. THE Matcher SHALL discard any `ScoredJob` whose `match.score` is less than `MATCH_SCORE_THRESHOLD`.
4. THE Matcher SHALL sort retained `ScoredJob` instances by `match.score` descending and SHALL truncate the result to at most `MAX_JOBS_AFTER_MATCH` entries.
5. FOR ALL output lists produced by the Matcher, `len(output) <= MAX_JOBS_AFTER_MATCH` AND `min(s.match.score for s in output) >= MATCH_SCORE_THRESHOLD` (cap-and-threshold invariant property).
6. FOR ALL output lists of length at least 2, `output[i].match.score >= output[i+1].match.score` for all valid `i` (descending-sort property).
7. WHEN a Gemini Flash call raises an exception, THE Matcher SHALL log the error and SHALL omit that job from the output without aborting other jobs.

### Requirement 11: Enricher Agent — Hunter.io Usage

**User Story:** As an operator, I want Hunter.io domain-search used sparingly within the 25/month free-tier limit, so that we don't exhaust quota mid-month.

#### Acceptance Criteria

1. WHERE `HUNTER_API_KEY` is non-empty, THE Enricher SHALL call Hunter.io `domain-search` for each `ScoredJob` whose resolved domain is not an ATS domain (`greenhouse.io`, `lever.co`, `ashbyhq.com`, `workday.com`, `icims.com`, `smartrecruiters.com`).
2. WHERE `HUNTER_API_KEY` is empty, THE Enricher SHALL emit one `EnrichedJob` per input `ScoredJob` with `hr_emails == []` and `hiring_manager == ""`.
3. THE Enricher SHALL track Hunter.io call count and SHALL cease calling Hunter.io once the count reaches 25 within the calendar month.
4. WHEN a Hunter.io request fails for any reason, THE Enricher SHALL fall back to `hr_emails == []` and `hiring_manager == ""` for that job and SHALL continue processing remaining jobs.
5. FOR ALL `ScoredJob` inputs of length `n`, THE Enricher SHALL emit a `list[EnrichedJob]` of length exactly `n` (length-preservation property).
6. FOR EACH `EnrichedJob.hr_emails` entry, THE entry SHALL match the regex `^[^@\s]+@[^@\s]+\.[^@\s]+$` (email-shape property).

### Requirement 12: Writer Agent — Cold Email Generation

**User Story:** As the candidate, I want the Writer to draft a 120–150 word personalized cold email plus three talking points and a sub-200-character LinkedIn message for every top-scoring job, so that I can send outreach immediately.

#### Acceptance Criteria

1. FOR EACH `EnrichedJob` whose `scored.match.score >= WRITER_SCORE_THRESHOLD`, THE Writer SHALL invoke `utils.llm.call_gemini_pro` to generate outreach content.
2. FOR EACH `EnrichedJob` whose `scored.match.score < WRITER_SCORE_THRESHOLD`, THE Writer SHALL emit a `FinalJob` with `email_draft = None` and SHALL NOT invoke Gemini Pro.
3. THE Writer prompt SHALL reference the four projects from Resume_Profile (`Bhavesh AI`, `Smart Parking & Surveillance System`, `Anomaly Detection in CCTV`, `Disaster Impact Analyzer`).
4. THE Writer SHALL parse the LLM response into an `EmailDraft` with non-empty `subject` and `body`, a `talking_points` list of at most three entries, and a `linkedin_message` string.
5. THE Writer SHALL truncate `linkedin_message` to at most 200 characters.
6. FOR ALL emitted `EmailDraft` instances, `len(email_draft.linkedin_message) <= 200` (LinkedIn-length invariant property).
7. FOR ALL emitted `EmailDraft` instances, `len(email_draft.talking_points) <= 3` (talking-points cap property).
8. FOR ALL `EnrichedJob` inputs of length `n`, THE Writer SHALL emit a `list[FinalJob]` of length exactly `n` (length-preservation property).
9. WHEN a Gemini Pro call raises an exception for a single job, THE Writer SHALL log the error and SHALL emit a `FinalJob` with `email_draft = None` for that job without aborting other jobs.

### Requirement 13: Notifier Agent — Google Sheets Output

**User Story:** As the candidate, I want every daily run appended to a dated tab in my Google Sheet with all required columns, so that I have a permanent, searchable record of every surfaced job.

#### Acceptance Criteria

1. WHERE `GOOGLE_SHEET_ID` and `GOOGLE_SHEETS_CREDENTIALS_PATH` are both non-empty AND the service account file exists, THE Notifier SHALL append results to the Google Sheet identified by `GOOGLE_SHEET_ID`.
2. THE Notifier SHALL create or reuse a worksheet whose title equals the Run_Date in `YYYY-MM-DD` format.
3. THE Notifier SHALL write a header row containing at minimum the columns `Date`, `Source`, `Company`, `Title`, `Location`, `Score`, `Verdict`, `Match Points`, `Concerns`, `Apply URL`, `HR Email`, `Email Draft`, and `Status`, in that relative order.
4. THE Notifier SHALL write one data row per `FinalJob` in the input list.
5. FOR EACH data row, THE `Status` column SHALL be written as the empty string so that the user can fill it manually.
6. IF the Google Sheets write raises any exception, THEN THE Notifier SHALL log the error and SHALL persist the Backup_File without aborting the run.

### Requirement 14: Notifier Agent — Backup File

**User Story:** As an operator, I want a local JSON backup of every run, so that I never lose results when Google Sheets is unreachable.

#### Acceptance Criteria

1. THE Notifier SHALL write a Backup_File at `data/backup_{Run_Date}.json` on every invocation, regardless of Google Sheets success.
2. THE Backup_File SHALL be valid JSON containing the keys `date`, `stats`, and `jobs`.
3. THE Backup_File `jobs` array SHALL contain exactly one entry per input `FinalJob`.
4. FOR EACH backup job entry, THE entry SHALL contain the keys `id`, `company`, `title`, `location`, `score`, `verdict`, `match_points`, `concerns`, `apply_url`, `hr_emails`, and `email_draft`.
5. FOR ALL `FinalJob` lists, the round-trip property `parse(serialize(jobs))` SHALL produce a list of dictionaries equivalent in `id`, `score`, and `verdict` to the input (backup round-trip property).

### Requirement 15: Notifier Agent — Telegram Summary

**User Story:** As the candidate, I want a Telegram message summarizing each run, so that I'm notified daily without needing to open the Sheet.

#### Acceptance Criteria

1. WHERE both `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` are non-empty, THE Notifier SHALL POST a `sendMessage` request to `https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage`.
2. THE Telegram message SHALL include the Run_Date, the total raw count, the after-filter count, the after-match count, the count of `STRONG_FIT` verdicts, and the count of `GOOD_FIT` verdicts.
3. THE Telegram message SHALL include up to five top picks sorted by `match.score` descending, each rendered as `{company} — {title} ({score}/100)`.
4. WHEN `PipelineStats.total_raw < 10`, THE Telegram message SHALL begin with the literal text `"Low job volume"`.
5. WHEN `PipelineStats.errors` is non-empty, THE Telegram message SHALL append at most five error strings under an `Errors` heading.
6. IF the Telegram API returns a non-200 status code, THEN THE Notifier SHALL log the status code and the response body and SHALL NOT raise an exception that aborts the run.

### Requirement 16: Pipeline Orchestration

**User Story:** As an operator, I want `main.py` to run all six agents in order with clear step labels, so that I can read the log and trace exactly which phase succeeded or failed.

#### Acceptance Criteria

1. THE module `main.py` SHALL execute the six agents in the strict order: Scout, Parser, Matcher, Enricher, Writer, Notifier.
2. THE module `main.py` SHALL log a step label for each agent at INFO level prior to invoking that agent.
3. THE module `main.py` SHALL maintain a `PipelineStats` instance that is updated with `total_raw`, `after_parse`, `after_match`, `after_enrich`, `after_write`, `strong_fits`, and `good_fits` as each agent completes.
4. WHEN any agent raises an unhandled exception, THE module `main.py` SHALL log the exception with stack trace, SHALL append a string description to `PipelineStats.errors`, and SHALL still attempt to send a Telegram error notification before exiting.
5. THE module `main.py` SHALL invoke the async Scout via `asyncio.run`.

### Requirement 17: Error Handling and Logging

**User Story:** As an operator, I want every error logged to a daily file with structured context, so that I can diagnose failures the next morning.

#### Acceptance Criteria

1. THE Pipeline SHALL configure `loguru` with a console sink at INFO level and a file sink at the path `logs/daily_{Run_Date}.log` at DEBUG level.
2. THE file sink SHALL use the format `{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} | {message}`.
3. THE file sink SHALL apply rotation at `10 MB` and retention of `30 days`.
4. EACH Scout source SHALL be wrapped in a try/except such that an exception in one source does not prevent others from completing.
5. WHEN a Gemini API call fails with a transient error, THE LLM helper SHALL retry up to `LLM_MAX_RETRIES` times using exponential backoff via `tenacity`.
6. IF the Pipeline run produces fewer than 10 raw jobs, THEN THE Notifier SHALL emit a Telegram alert containing the literal text `"Low job volume"`.
7. IF the Google Sheet write fails, THEN THE Notifier SHALL ensure the Backup_File at `data/backup_{Run_Date}.json` exists and is valid JSON before the Pipeline exits.

### Requirement 18: Learning Loop

**User Story:** As the candidate, I want the Matcher to read recent feedback from past runs so its scoring calibrates to my actual decisions, and I want a separate sync script to update feedback from the Sheet.

#### Acceptance Criteria

1. AT THE START of each Matcher invocation, THE Matcher SHALL attempt to read the Feedback_File at `data/feedback.json`.
2. WHEN the Feedback_File exists and is valid JSON, THE Matcher SHALL parse it into a list of `FeedbackEntry` instances and SHALL pass at most the last 50 entries into the Gemini Flash prompt as calibration context.
3. WHEN the Feedback_File is missing or unparseable, THE Matcher SHALL log a warning and SHALL proceed with empty calibration context.
4. THE script `scripts/sync_feedback.py` SHALL connect to Google Sheets using the same service account credentials as the Notifier.
5. THE script `scripts/sync_feedback.py` SHALL iterate every worksheet in the Google Sheet and SHALL collect rows whose `Status` cell equals one of `APPLIED`, `MAYBE`, or `REJECTED` (case-insensitive after `.upper()`).
6. THE script `scripts/sync_feedback.py` SHALL compute `job_id = generate_job_id(company, title, location)` for each collected row using `utils.helpers.generate_job_id`.
7. THE script `scripts/sync_feedback.py` SHALL append only new entries (those whose `job_id` is not already in the Feedback_File) and SHALL persist the resulting list to `data/feedback.json`.
8. FOR ALL repeated invocations of `scripts/sync_feedback.py` against an unchanged Sheet, THE Feedback_File contents SHALL be identical to the contents after the first invocation (idempotence property).

### Requirement 19: LLM Helper Behavior

**User Story:** As an operator, I want every Gemini call to retry on transient errors, parse JSON robustly, and respect rate limits, so that one flaky network blip doesn't kill the run.

#### Acceptance Criteria

1. THE function `utils.llm.call_gemini_flash` SHALL configure the Gemini SDK exactly once per process using `GEMINI_API_KEY`.
2. THE function `utils.llm.call_gemini_flash` SHALL be wrapped with a `tenacity.retry` decorator configured with `stop_after_attempt(LLM_MAX_RETRIES)` and `wait_exponential` backoff.
3. THE function `utils.llm.call_gemini_flash` SHALL request `response_mime_type="application/json"` from the Gemini SDK.
4. THE function `utils.llm.call_gemini_pro` SHALL be wrapped with the same retry decorator as `call_gemini_flash`.
5. THE function `utils.llm.parse_json_response` SHALL accept LLM output containing markdown code fences, leading thinking blocks, or trailing text, and SHALL return the parsed JSON object.
6. FOR ALL strings `s` of the form `"```json\n" + json.dumps(d) + "\n```"` for any JSON-serializable dict `d`, `parse_json_response(s) == d` (markdown-fence round-trip property).
7. FOR ALL JSON-serializable dicts `d`, `parse_json_response(json.dumps(d)) == d` (plain-JSON round-trip property).
8. THE class `utils.llm.RateLimiter` SHALL block such that no more than `max_per_minute` calls to `wait_if_needed` complete within any 60-second sliding window (rate-limit invariant property).

### Requirement 20: Helper Utilities Correctness

**User Story:** As a developer, I want shared helpers (id generation, date normalization, age check, remote classification) to behave deterministically, so that all agents produce consistent output.

#### Acceptance Criteria

1. THE function `utils.helpers.generate_job_id` SHALL return a string of length 16 containing only lowercase hex characters (regex `^[0-9a-f]{16}$`).
2. FOR ALL strings `c`, `t`, `l`, `generate_job_id(c, t, l) == generate_job_id(c.upper(), t.upper(), l.upper())` (case-insensitivity property).
3. FOR ALL strings `c`, `t`, `l`, `generate_job_id(c, t, l) == generate_job_id("  " + c, t, l + "  ")` (whitespace-trim property).
4. THE function `utils.helpers.normalize_date` SHALL return either an empty string or a string matching the regex `^\d{4}-\d{2}-\d{2}$`.
5. FOR ALL valid `YYYY-MM-DD` strings `s`, `normalize_date(s) == s` (idempotence property).
6. THE function `utils.helpers.is_job_too_old` SHALL return `True` when the difference between today's date and a parseable input date strictly exceeds `JOB_MAX_AGE_DAYS` days, and SHALL return `False` otherwise.
7. THE function `utils.helpers.classify_remote_type` SHALL return one of `"remote"`, `"hybrid"`, `"onsite"`, or `"unknown"`.
8. THE function `utils.helpers.truncate_text` SHALL return a string whose length is less than or equal to its `max_chars` argument (length invariant property).

### Requirement 21: Schema Validation

**User Story:** As a developer, I want every inter-agent boundary validated by a Pydantic model, so that bad data fails loudly at construction time rather than silently downstream.

#### Acceptance Criteria

1. THE module `models/schemas.py` SHALL define `Pydantic` `BaseModel` subclasses for `RawJob`, `ParsedJob`, `MatchResult`, `ScoredJob`, `EnrichedJob`, `EmailDraft`, `FinalJob`, `FeedbackEntry`, `TargetCompany`, and `PipelineStats`.
2. THE class `MatchResult` SHALL declare field constraints `score: int = Field(ge=0, le=100)`, `skills_match: int = Field(ge=0, le=40)`, `experience_fit: int = Field(ge=0, le=25)`, `location_fit: int = Field(ge=0, le=15)`, `salary_signal: int = Field(ge=0, le=10)`, and `company_quality: int = Field(ge=0, le=10)`.
3. THE class `ParsedJob` SHALL declare `description: str = Field(max_length=2000)`.
4. THE module `models/schemas.py` SHALL define enums `RemoteType`, `JobSource`, `Verdict`, and `FeedbackStatus`.
5. IF an agent attempts to construct a model with field values outside its declared constraints, THEN Pydantic SHALL raise `ValidationError` and the calling agent SHALL log the error and skip that record.

### Requirement 22: Deliverables and Code Quality

**User Story:** As a reviewer, I want pinned dependencies, a quick-start README, a click-by-click setup guide, and a credit-free dry-run script, so that the project is reproducible and reviewable.

#### Acceptance Criteria

1. THE file `requirements.txt` SHALL exist at the project root and SHALL pin every dependency to an exact version using the `==` operator.
2. THE file `requirements.txt` SHALL include `google-generativeai`, `gspread`, `python-telegram-bot`, `requests`, `aiohttp`, `python-dotenv`, `pydantic`, `loguru`, and `tenacity`.
3. THE file `README.md` SHALL exist at the project root and SHALL document the architecture, pipeline flow, project structure, and quick-start commands.
4. THE file `SETUP.md` SHALL exist at the project root and SHALL document each external service setup (Gemini API, GCP project, SerpAPI, Google Sheets service account, Telegram bot, Hunter.io, Windows Task Scheduler).
5. THE file `test_run.py` SHALL exist at the project root and SHALL run the full Pipeline using `unittest.mock.patch` to replace `utils.llm.call_gemini_flash` and `utils.llm.call_gemini_pro`.
6. WHEN `test_run.py` is executed, THE script SHALL exit with code `0` and SHALL produce a Backup_File without making any real outbound API calls (zero-network property — verified by patching `requests` and `aiohttp` at the integration test boundary).
7. EVERY function in `agents/`, `utils/`, `models/`, and `scripts/` SHALL declare at least one type-hinted parameter return type (excluding `__init__` and trivial generators).
8. EVERY public function and class in `agents/`, `utils/`, and `scripts/` SHALL include a docstring of at least one line.
9. THE Scout SHALL use `async`/`await` for all parallel source calls.
10. NO module under `agents/`, `utils/`, `models/`, `scripts/`, `main.py`, or `test_run.py` SHALL contain a `print(...)` call for production logging (logging SHALL go through `loguru`); top-level user-facing banners in `main.py` and `test_run.py` are exempt.

### Requirement 23: Audit Suite Deliverable

**User Story:** As the candidate, I want a runnable audit suite that mechanically checks every requirement above, so that I can re-run it any time and immediately see which acceptance criteria fail.

#### Acceptance Criteria

1. THE Audit_Suite SHALL live under a single directory `tests/audit/` at the project root.
2. THE Audit_Suite SHALL be runnable via the single command `pytest tests/audit/` and SHALL exit with code `0` only when every requirement in this document passes.
3. FOR EACH numbered requirement in this document, THE Audit_Suite SHALL contain at least one test whose name references that requirement number (e.g., `test_req_08_parser_filter_correctness`).
4. FOR EACH acceptance criterion that this document marks as a property (Requirements 5.7, 6.3, 6.6, 7.3, 7.4, 9.5, 9.7, 10.5, 10.6, 11.5, 11.6, 12.6, 12.7, 12.8, 14.5, 18.8, 19.6, 19.7, 19.8, 20.2, 20.3, 20.5, 20.8), THE Audit_Suite SHALL include a `hypothesis`-based property test that exercises the property over generated inputs.
5. THE Audit_Suite SHALL include integration smoke tests for Scout source coverage (Requirement 4.1), Notifier Sheets write (Requirement 13), and Notifier Telegram send (Requirement 15) using mocked HTTP at the `requests`/`aiohttp` boundary.
6. THE Audit_Suite SHALL produce a final summary report mapping each requirement number to `PASS` or `FAIL`, written to `data/audit_report_{Run_Date}.md`.
7. THE Audit_Suite SHALL run in under 5 minutes on a typical developer laptop without any real outbound API calls.
