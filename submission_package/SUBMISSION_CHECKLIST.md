# IEEE Access submission checklist

Source: [Preparing Your Article](https://ieeeaccess.ieee.org/authors/preparing-your-article/) and
[Submission Guidelines](https://ieeeaccess.ieee.org/authors/submission-guidelines/), read 2026-12-18.

## You must supply

- [ ] `paper/authors.tex`: affiliation and e-mail for all five authors, corresponding author, funding
      statement, and a short biography for **every** author (photo optional). IEEE returns papers
      without all biographies.
- [ ] Full names as you want them published, identical in the byline and the biography. IEEE asks for
      the most complete form, so expand initials (MP, VM, T) if you can. The author list cannot normally change after submission.
- [ ] AI-use statement in the Acknowledgment (`paper/sections/09_backmatter.tex`). **Currently missing:**
      it was removed on 2026-12-18. IEEE requires it, and the cover letter refers to it.
- [ ] `paper/authors.tex`, `\ReportInstitution`: where the project report was submitted. The paper
      shares text and tables with that report, so it is cited.
- [ ] Author order. The paper has Bodapati, Vignes, Mahalakshmi, Sri Harini, Keerthika; the project report has
      Bodapati, Mahalakshmi, Sri Harini, Vignes. All five must agree on one order, and each must
      meet IEEE's authorship definition.
- [ ] `cover_letter.md`: date, DOI (if archived), funding and competing interests, signature.
- [ ] ORCID for the submitting author, public and populated.
- [ ] Budget: the article processing charge is $2,160 plus tax if accepted.

Then rebuild:

```bash
make -C paper check package
```

## Upload at the IEEE Publishing Portal

| Portal item | File or value |
|---|---|
| Main manuscript (PDF) | `IEEE_Access_Manuscript.pdf` |
| LaTeX source | `IEEE_Access_LaTeX_Source.zip` (main file `access.tex`, pdfLaTeX) |
| Supplementary material | `IEEE_Access_Supplementary.pdf` |
| Manuscript type | Research Article |
| Keywords (3-10) | AIOps; cloud computing; data pipelines; evaluation methodology; large language models; multi-agent systems; policy-based management; software reliability |

- [ ] Check that the portal extracted all five authors.
- [ ] Run the portal's IEEE Grammar Checker (required).
- [ ] Not under review anywhere else. The repository also holds a Scientific Reports version of this
      paper (`submission_package/ScientificReports/`): submit to one journal only.

## Already met

- [x] Official IEEE Access LaTeX template, double column; PDF built from the same source; under 40 MB
- [x] 15 pages with placeholder biographies (IEEE asks for under 20)
- [x] Abstract 150-250 words, one paragraph, no abbreviations or citations
- [x] Abbreviations defined at first use in the body
- [x] 36 references; those with a DOI in the earlier draft were matched to Crossref or DataCite on
      2026-12-18, the three added since on 2026-12-20; entries without a DOI were not re-checked
- [x] Earlier draft: no meaningful overlap with the base paper (0.1%) or 12 other arXiv references
      (6-word matches); not repeated for the current text. This is a local check, not IEEE's own similarity scan
- [x] Full proofread; equations follow IEEE's "Editing Mathematics" guide
- [x] Numbers, units, captions and spelling follow the Editorial Style Manual; references follow the
      Reference Guide
- [x] Data and code availability statement; fonts embedded

## Not verified

- [x] An earlier draft in this template compiled with pdfLaTeX on Overleaf (reported by the author, 2026-12-18).
- [ ] Repeat the Overleaf compile with the final zip and check the page count and figures.
