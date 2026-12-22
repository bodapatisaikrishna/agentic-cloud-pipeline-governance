# Cover letter: Scientific Reports (template)

Fill in the bracketed fields before submitting. Every number below is quoted from the manuscript.

---

[Date]

The Editors, *Scientific Reports*

Dear Editors,

We submit the Article "An Evaluation of a Policy-Gated Agentic Framework for Autonomous Governance
of Cloud Data Pipelines" for consideration in *Scientific Reports*.

Large language model (LLM) agents are starting to act on production infrastructure behind policy
engines that approve each proposed action. A recent design of this kind for cloud data pipelines
reported large gains in recovery time, cost and manual workload without saying whether a real model
produced them. We re-implemented the design and evaluated it in a 560-run campaign, running one code
path with a live remote model and with the deterministic mock that the system's own tests use.

- The two evaluations disagree in kind: the mock recovers in a median of 0.193 s and always chooses an
  accepted mitigation; the live system needs 235 s and chooses one in 34 of 80 runs, although it is
  told which fault occurred.
- Manual-intervention requests rise (median 1 to 6 per run), and two idealized responders that use no
  LLM recover faster than the agents.
- The apparent savings against static orchestration come from a flaw in the simulated on-call engineer,
  which we found after the campaign and report in full, and from an assumed provisioning gap.
- An adversarial corpus graded by an independent oracle exposed two contract-layer gaps and a
  policy-engine release that fails open on 38 cases; after the fixes, all 3,867 unsafe cases are
  contained on the pinned release (Wilson 95% lower bound 0.9990).

We think the work suits *Scientific Reports* because it is a technically sound, reproducible
evaluation whose main result, that a mock-based and a live evaluation of the same agent system lead to
different conclusions, matters to any field that evaluates LLM agents with simulated components. The
negative and qualified findings are reported with effect sizes, intervals and the direction of every
known bias. Every table, figure and number is regenerated from the committed per-run data by one
command, and the code and data are public at
https://github.com/bodapatisaikrishna/agentic-cloud-pipeline-governance [and archived at DOI].

The manuscript has not been published and is not under consideration elsewhere. [We have had no prior
discussions with a Scientific Reports Editor about this work.] The use of generative AI tools is
documented in Methods; the authors take responsibility for all content. [Competing interests: "The
authors declare no competing interests," or details.]

Suggested reviewers (optional): [name, affiliation, email, and why each is suitable; ideally 3 to 5,
with no recent collaboration with the authors].

Reviewers to exclude (optional): [names and reasons].

Sincerely,

Keerthika T (corresponding author), [ORCID]
Amrita School of Artificial Intelligence, Amrita Vishwa Vidyapeetham, Coimbatore 641112, India
t_keerthika@cb.amrita.edu, [telephone]

---

Keywords for the submission system (up to 6): large language models; AI agents; cloud computing;
data pipelines; policy-based governance; evaluation methodology.
