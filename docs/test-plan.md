# Test plan & approved test cases

## Automated (pytest — `backend/tests/`)
`test_calculators.py`
| Test | Asserts |
|---|---|
| knit hand-calculation | area 0.844 m²/pc @180 GSM; required kg/m matches manual formula |
| woven marker method | length method selected; gross length = net/efficiency×(1+wastage) |
| size breakdown | totals sum, larger chest ⇒ heavier piece, gross > net |
| pieces per width | 100 cm garment in 300 cm fabric ⇒ 3 |
| costing USD | subtotal, FOB chain, per-piece, BDT↔USD cross-check |
| costing BDT | currency + USD conversion |
| CM override | direct CM replaces cutting+sewing |
| invalid inputs | efficiency 0/101, wastage −1/60 raise |
| zero quantity | raises |

`test_api.py`
| Test | Asserts |
|---|---|
| health | status + ai_mode |
| duplicate email | 400 |
| wrong password | 401 |
| unauthenticated access | 401 on products and calculators |
| product lifecycle | create, revise (rev 2), duplicate, measurements, BOM |
| documents | tech pack PDF, BOM/measurement Excel, costing Excel, duplicate, delete |
| AI dev mode | no suggested measurements, warning present, review flag persisted |
| org isolation | other org gets 404 / filtered list |
| plans | list order, invalid plan 400, billing notice |
| admin guard | non-admin 403 |
| calculator validation | engine ValueError → HTTP 400 |

Run: `pytest backend/tests -v`

## Manual QA checklist
- [ ] Landing page loads on 360 px, 768 px, 1440 px.
- [ ] Register with organisation → dashboard shows organisation workspace.
- [ ] Tech pack: upload PNG → dev-mode warning visible → save reviewed draft.
- [ ] Add/remove measurements; add/remove BOM lines.
- [ ] Fabric calculator prefills from product measurements when opened with `?product=<id>`.
- [ ] Costing: change currency to BDT; figures switch; Excel export opens in LibreOffice.
- [ ] Documents: download, duplicate, delete.
- [ ] Admin (super_admin): stats, role change, deactivate user, audit log.
- [ ] Second account cannot see the first account's products/documents.
