# Primary TSS Map Inventory (E9 v4, stages T1 and T1b)

Status: T1 inventory (2026-11-12, log R-164); T1b confirmation (2026-11-12).
Nothing was downloaded and no record was read. Every reference below was
checked against Europe PMC or the article page; rows still marked `to_confirm`
need the full text or supplement before acquisition.

## Purpose

E9 asks that the TSS index of each positive is declared by the source or verified
against a reference (`specs/sequence_window_policy.md`). The current gaps are
as follows:

- **CDBProm:** index 500 of the 1,001-nt positives is undocumented (F-018) and
  verified only for *C. pneumoniae* (F-154). In the released matrix, the
  *H. pylori* offset is not uniform (`docs/dataset_reconstruction_sources.md`).
- **iPro-MP:** the native −60..+20 windows have TSS index 60 as declared by the
  source; none is verified (F-179).
- **CNNProm:** windows are native.

The audit design (stage T2) uses this inventory. Verification feeds a
predeclared "verified positives only" sensitivity of R-163; the primary analysis
keeps the declared anchor.

## T1b corrections to T1

1. **CDBProm references 24–28 are genome papers, not TSS maps.** Table 1 of
   Martinez et al. (2024, NAR Genom. Bioinform. 6:lqae018, PMC10880602) cites
   (24) PMID 21914895, *B. amyloliquefaciens* XH7 genome; (25) PMID 10192388,
   *C. pneumoniae* and *C. trachomatis* genomes; (26) PMID 11677609,
   *S.* Typhimurium LT2 genome, cited for *K. pneumoniae* MGH 78578 (an
   apparent citation error); (27) PMID 12000953, *S. coelicolor* genome;
   (28) PMID 22193367, *Synechocystis* PCC 6803 resequencing. The other six
   organisms (*Anabaena*, *C. glutamicum*, *H. pylori*, *M. tuberculosis*,
   *P. aeruginosa*, *S.* Typhimurium) are "Unpublished". The article only says
   the 15,654 promoters come "from previously published transcriptomic data".
   **Consequence:** the TSS source of no CDBProm dataset is named, so the
   T1 split (five `extraction_verified`, six `independently_verified`) does not
   hold. Every published map is a candidate `independently_verified` source,
   with the caveat that the unnamed source may be the same study; the audit
   cannot rule this out. F-154 (*C. pneumoniae*, PMID 21989159) is in the same
   position.
2. **PMID 27748404 is not an *E. coli* K-12 map.** It is "The primary
   transcriptome of the *Escherichia coli* O104:H4 pAA plasmid" (Sci Rep 2016,
   PMC5066232). It cannot serve as a second source for MG1655. The
   MG1655 dRNA-seq map of Thomason et al. 2015 (J Bacteriol, PMID 25266388,
   PMC4288677) is the candidate instead.
3. **The three organisms without a map in T1 all have one.** They are listed
   below and are the PPD source studies.

## iPro-MP: PPD source studies

Su et al. 2025 (Genome Biol. 26:353, PMC12516880) cites only PPD (its ref. 20,
PMID 33539888) and gives one GenBank accession per species (Table 3); it names
no per-species TSS study. The PPD article is not open access and
`lin-group.cn` did not respond. The PPD "References" page was read from the
Internet Archive snapshot of 2023-06-06
(`http://web.archive.org/web/20230606104133id_/http://lin-group.cn/database/ppd/references.php`,
SHA-256 of the HTML `57c7e31e…19814aa`, kept only in the session scratchpad).
Its genome-wide entries [134]–[154] name one study per species. The
species-to-study link below is by organism name and strain in the title; PPD
does not publish it per record, so it remains an inference (`inferred_source`).

| ID | Organism (Table 3 accession) | PPD source study (PPD ref.) | Strain in source | Independent map candidate |
| --- | --- | --- | --- | --- |
| 01 | *A. baumannii* ATCC 17978 (CP000521.1) | Prados et al. 2016, TSS-EMOTE, BMC Genomics, PMID 27806702 [134] | ATCC 17978, CP000521 | Kröger et al. 2018, NAR, PMID 29986115, dRNA-seq ATCC 17978 |
| 02 | *B. japonicum* USDA 110 (NC_004463.1) | Čuklina et al. 2016, BMC Genomics [141] | USDA 110 | none found |
| 03 | *B. cenocepacia* J2315 (AM747720–22.1) | Sass et al. 2015, BMC Genomics, PMID 26462475 [140] | J2315 | none found |
| 04–07 | *C. jejuni* RM1221, 81116, 81-176, NCTC 11168 | Dugar et al. 2013, PLoS Genet, PMID 23696746 [137] | all four | none found |
| 08 | *C. diphtheriae* NCTC 13129 (NC_002935.2) | Wittchen et al. 2018, BMC Genomics, GEO GSE98202 [135] | NCTC 13129 | none found |
| 09 | *C. glutamicum* ATCC 13032 (BX927147.1) | Pfeifer-Sancar et al. 2013, PMID 24341750 [152]; Albersmeier et al. 2017, J Biotechnol [154] | ATCC 13032 | none independent of the Kalinowski group |
| 10 | *E. coli* K-12 MG1655 (NC_000913.3) | RegulonDB v8.0, PMID 23203884 [7] | MG1655 | Thomason et al. 2015, PMID 25266388 |
| 11 | *H. volcanii* DS2 (NC_013967.1) | Babski et al. 2016, BMC Genomics, GEO GSE82206 [144] | DS2 | none found |
| 12 | *H. pylori* 26695 (NC_000915.1) | Bischler et al. 2015, Methods, PMID 26091613 [149] | 26695 | Sharma et al. 2010, Nature, PMID 20164839 (same group and partly the same data: not independent) |
| 13 | *Nostoc* PCC 7120 (NC_003272.1) | Mitschke et al. 2011b, PNAS, PMID 22135468 [148] | PCC 7120 | Flaherty et al. 2011, BMC Genomics, PMID 21711558 (directional RNA-seq; TSS resolution to_confirm) |
| 14 | *P. riograndensis* SBR5 (NZ_LN831776.1) | Brito et al. 2017, BMC Genomics, PMID 29100491 [150] | SBR5 | none found |
| 15 | *P. putida* KT2440 (NC_002947.3) | D'Arrigo et al. 2016, Environ Microbiol, PMID 27111755 [143] (not OA; Table S2 acquired 2026-12-06, kept local, R-720) | KT2440 | none found |
| 16 | *S. flexneri* 5a M90T (NZ_CP037923.1) | Cervantes-Rivera et al. 2020, BMC Genomics, PMID 32252626 [153] | M90T | none found |
| 17 | *S. meliloti* 1021 (NC_003047.1) | Schlüter et al. 2013, BMC Genomics, PMID 23497287 [139] | 1021 | none found |
| 18 | *S. aureus* MW2 (NC_003923.1) | Prados et al. 2016 [134] | MW2, NC_003923 | none found |
| 19 | *S. epidermidis* ATCC 12228 (NC_004461.1) | Prados et al. 2016 [134] | ATCC 12228, NC_004461 | none found |
| 20 | *S. elongatus* PCC 7942 (CP000100.1) | Vijayan et al. 2011, Genome Biol, PMID 21612627 [138] | PCC 7942 (to_confirm) | none confirmed |
| 21 | *T. kodakarensis* KOD1 (NC_006624.1) | Jäger et al. 2014, BMC Genomics, PMID 25127548 [136] | KOD1 | none found |
| 22 | *X. campestris* pv. *campestris* B100 (AM920689.1) | Alkhateeb et al. 2016, J Biotechnol 225:18–28 [146] (not OA) | B100 | none found |
| 23 | *B. subtilis* 168 (NC_000964.3) | no genome-wide entry in [134]–[154]; PPD *B. subtilis* records come from single-promoter papers | 168 | Nicolas et al. 2012, Science, PMID 22383849 (condition-dependent transcriptome; TSS table to_confirm) |

Status rule for iPro-MP: a match to the PPD source study is
`extraction_verified`; a match to the independent candidate is
`independently_verified`. Nineteen datasets have only the source study.

## CDBProm: candidate maps

The CDBProm accession is the one in Table 1 of the article. All published maps
below are candidates for `independently_verified` (see correction 1).

| Organism (CDBProm accession) | Candidate map | Map strain | Assembly issue |
| --- | --- | --- | --- |
| *C. pneumoniae* CWL029 (AE001363.1) | PMID 21989159 (done, F-154) | CWL029 | none |
| *Anabaena*/*Nostoc* PCC 7120 (CP034058.1) | Mitschke et al. 2011b, PMID 22135468 | PCC 7120 | map on the older BA000019/NC_003272; liftover to CP034058.1 needed |
| *B. amyloliquefaciens* XH7 (CP002927.1) | PMID 26133043, Gene 2015, RNA-seq of XH7 (not OA; TSS table to_confirm) | XH7 | to_confirm |
| *C. glutamicum* ATCC 13032 (BA000036.3) | Pfeifer-Sancar 2013, PMID 24341750 | ATCC 13032 | map on BX927147; BA000036 is the Kyowa sequence of the same strain: liftover |
| *H. pylori* 26695 (CP003904.1) | Sharma 2010, PMID 20164839; Bischler 2015, PMID 26091613 | 26695 | map on NC_000915 (AE000511); CP003904 is a resequenced 26695; offset in CDBProm not uniform |
| *K. pneumoniae* MGH 78578 (CP000647.1) | Kim et al. 2012, PLoS Genet, PMID 22912590 | to_confirm | to_confirm |
| *M. tuberculosis* H37Rv (CP110619.1) | Cortes et al. 2013, Cell Rep, PMID 24268774 | H37Rv | map on NC_000962.3; liftover to CP110619.1 |
| *P. aeruginosa* UCBPP-PA14 (CP034244.1) | Wurtzel et al. 2012, PLoS Pathog, PMID 23028334 | PA14 (to_confirm) | map on NC_008463; liftover |
| *S.* Typhimurium SL1344 (CP133487.1) | Kröger et al. 2012, PNAS, PMID 22538806 | SL1344 | map on FQ312003; liftover |
| *S. coelicolor* A3(2) (AL939104.1) | Jeong et al. 2016, Nat Commun, PMID 27251447 | A3(2) | AL939104 is a contig of AL645882; coordinate shift |
| *Synechocystis* PCC 6803 (AP012276.1) | Mitschke et al. 2011a, PNAS, PMID 21245330; Kopf et al. 2014, DNA Res, PMID 24935866 | PCC 6803 | map on BA000022; AP012276 is substrain GT-I: liftover |

## CNNProm

- *E. coli* MG1655: RegulonDB TSS, local execution only
  (`docs/regulondb_license_compliance.md`); Thomason 2015 as second source.
- *B. subtilis* 168: Nicolas 2012 (to_confirm, see iPro-MP 23).

## Expected coverage

- **CDBProm, 10 datasets:** a candidate map for each; all
  `independently_verified` candidates; *B. amyloliquefaciens* and
  *K. pneumoniae* need the strain and table confirmed.
- **iPro-MP, 23 datasets:** a PPD source study for 22 (all
  `extraction_verified` at most); an independent candidate for four
  (*A. baumannii*, *E. coli*, *Nostoc*, and *B. subtilis*, the last with no
  source study). `no_map` is not expected for any dataset.
- **CNNProm, 2 datasets:** *E. coli* via RegulonDB (local) and Thomason 2015;
  *B. subtilis* via Nicolas 2012 (to_confirm).

## Proposed downloads (T3, for owner authorization)

Sizes are not yet measured; each will be read from an HTTP `HEAD` before
download and recorded with the SHA-256. Licences come from the article page;
"to_confirm" means the supplement licence was not read.

| # | Item | Source page | Licence | Use |
| --- | --- | --- | --- | --- |
| D1 | Prados 2016 Additional file 3 (Table S2, XLSX, ~3 MB as stated) | PMC5094136 | CC BY 4.0, data CC0 | iPro-MP 01, 18, 19 |
| D2 | Kröger 2018 TSS supplement | PMC6182133 | to_confirm (NAR OA) | iPro-MP 01 independent |
| D3 | Čuklina 2016 TSS GFF (GEO GSE69059) | GEO | GEO public | iPro-MP 02 |
| D4 | Sass 2015 TSS table | PMID 26462475 supplement | to_confirm (BMC, CC BY) | iPro-MP 03 |
| D5 | Dugar 2013 TSS tables (four strains) | PMC of PMID 23696746 | to_confirm (PLoS, CC BY) | iPro-MP 04–07 |
| D6 | Wittchen 2018 TSS table | PMC5784534 | to_confirm (BMC, CC BY) | iPro-MP 08 |
| D7 | Pfeifer-Sancar 2013 TSS table | PMID 24341750 supplement | to_confirm (BMC, CC BY) | iPro-MP 09, CDBProm |
| D8 | Thomason 2015 TSS table | PMC4288677 | to_confirm | *E. coli* second source |
| D9 | Babski 2016 TSS table (GEO GSE82206) | BMC / GEO | to_confirm | iPro-MP 11 |
| D10 | Bischler 2015 and Sharma 2010 TSS tables | PMID 26091613; PMID 20164839 | acquired 2026-12-07 (Elsevier CDN mmc3; Nature SI Table 4); no open licence; kept local (manifests/provenance/bischler2015_hpylori_tss_v1, sharma2010_hpylori_tss_v1, R-803, F-235) | iPro-MP 12, CDBProm |
| D11 | Mitschke 2011b TSS table | PMC3250118 Dataset S1 | acquired 2026-12-06 through the owner's Chrome; free to read, no open licence; kept local (manifests/provenance/mitschke2011b_nostoc_tss_v1, R-740, F-233) | iPro-MP 13, CDBProm *Anabaena* (source of both) |
| D12 | Brito 2017 TSS table | PMID 29100491 | to_confirm (BMC, CC BY) | iPro-MP 14 |
| D13 | D'Arrigo 2016 TSS table | PMID 27111755 (Wiley, not OA) | acquired 2026-12-06 through the owner's browser session; no license stated, kept local under data/acquired, not redistributed (manifests/provenance/darrigo2016_putida_tss_v1, R-720, F-230) | iPro-MP 15 |
| D14 | Cervantes-Rivera 2020 TSS table | PMC7132871 | to_confirm (BMC, CC BY) | iPro-MP 16 |
| D15 | Schlüter 2013 TSS table | PMC3616915 | to_confirm (BMC, CC BY) | iPro-MP 17 |
| D16 | Vijayan 2011 TSS table | PMID 21612627 | to_confirm | iPro-MP 20 |
| D17 | Jäger 2014 TSS table | PMC4247193 | to_confirm (BMC, CC BY) | iPro-MP 21 |
| D18 | Alkhateeb 2016 TSS table | J Biotechnol 225:18 (Elsevier, not OA) | acquired 2026-12-07 from the Elsevier CDN (mmc2); no open licence; kept local (manifests/provenance/alkhateeb2016_xcampestris_tss_v1, R-803, F-235) | iPro-MP 22 |
| D19 | Nicolas 2012 transcript/TSS table | PMID 22383849 (Science, not OA) | acquired 2026-12-07 (Table S4, up-shifts, authors' INRAE page); tiling-array resolution of about 22 nt; kept local (manifests/provenance/nicolas2012_bsubtilis_tss_v1, R-803, F-235) | iPro-MP 23, CNNProm |
| D20 | Cortes 2013 TSS table | PMC of PMID 24268774 | to_confirm (Cell Rep, CC BY) | CDBProm *M. tuberculosis* |
| D21 | Wurtzel 2012 TSS table | PMC3460626 | to_confirm (PLoS, CC BY) | CDBProm *P. aeruginosa* |
| D22 | Kröger 2012 TSS table | PMC3356629 Dataset S2 | acquired 2026-12-06 through the owner's Chrome; free to read, no open licence; kept local (manifests/provenance/kroger2012_typhimurium_tss_v1, R-740, F-233) | CDBProm *S.* Typhimurium (source) |
| D23 | Jeong 2016 TSS table | PMC4895711 | to_confirm (Nat Commun) | CDBProm *S. coelicolor* |
| D24 | Mitschke 2011a and Kopf 2014 TSS tables | PMID 21245330; PMC4195498 | to_confirm | CDBProm *Synechocystis* |
| D25 | Kim 2012 TSS table | PMC3415461 | to_confirm (PLoS, CC BY) | CDBProm *K. pneumoniae* |
| D26 | PMID 26133043 supplement | Gene 2015 (not OA) | acquired 2026-12-07 from the Elsevier CDN (mmc5, Table s5); no open licence; kept local (manifests/provenance/xh7_gene2015_bamyloliquefaciens_tss_v1, R-803, F-235) | CDBProm *B. amyloliquefaciens* |
| D27 | Genome assemblies for liftover (map assemblies listed above) | NCBI Nucleotide | public | CDBProm liftover |

No RegulonDB file is listed: RegulonDB is used only on this machine under its
licence.

## Outcome (T4, R-169)

The final map specifications are in `configs/prokaryotic_eligibility_audit_v4.yaml` (SHA-256
`21200884…`), `e9.maps`. Changes after the design above: Kröger 2018 added as the independent
map for iPro-MP 01, carried from CP012004.1 (`tss_map_acquisition_v2`, R-167); Čuklina 2016 read
from Table S3 instead of the GFF (F-190); RegulonDB carried to NC_000913.2 for CNNProm *E. coli*
(F-191). Per-dataset results and per-record statuses are in
`outputs/reports/prokaryotic_eligibility_audit_v4/datasets/`; the summary is F-189.
