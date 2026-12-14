# NyayaMitra Data Source Licensing & Terms Compliance

NyayaMitra indexes **only open and official Indian public-sector legal and welfare data sources**, tracked in [`sources.yaml`](../sources.yaml). Every retrieved answer displays the source name and `last_fetched` date.

| Source ID | Source | License / Terms | Compliance Controls |
|---|---|---|---|
| `indiacode` | [India Code](https://www.indiacode.nic.in) | Official Government of India statutory repository (Legislative Department, Ministry of Law & Justice). Public legislative texts. | `robots.txt` check via `PoliteHttpFetcher`, rate limit >= 1 req/2s, descriptive `User-Agent`, raw PDF caching, Act & Section attribution. |
| `aws_sc_judgments` | [Indian Supreme Court Judgments (AWS Open Data)](https://indian-supreme-court-judgments.s3.amazonaws.com) | Public court judgments; metadata compiled under CC-BY-4.0 / public judicial records. | Unsigned S3 requests; preserves case citation, court, bench, and decision date. |
| `aws_hc_judgments` | [Indian High Court Judgments (AWS Open Data)](https://indian-high-court-judgments.s3.amazonaws.com) | Public High Court judgments; metadata under CC-BY-4.0. | Unsigned S3 requests; preserves court code, CNR/citation, and date. |
| `myscheme` | [myScheme National Platform](https://www.myscheme.gov.in) | Official Government of India welfare scheme portal (NeGD / MeitY). | `robots.txt` check, rate throttling, attributes Ministry/State Department and official portal URL. |
| `data_gov_in` | [Open Government Data Platform India](https://data.gov.in) | Government Open Data License - India (GODL). | Dataset title, Ministry, and `data.gov.in` URL retained. |
| `maharashtra_gr` | [Government of Maharashtra GR Portal](https://gr.maharashtra.gov.in) | Official Government Resolutions (optional module, disabled by default). | Respects `enabled` flag, polite throttling, Devanagari OCR (`mar+eng`), retains GR unique code and department. |
