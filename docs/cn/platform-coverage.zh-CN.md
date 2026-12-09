# 平台覆盖：NIH 预印本强制 vs 本仓现状

- **截至**：2026-12-08（v0.20.3）
- **性质**：规格 / 差距分析。本文不是承诺；要改什么写在 §4。
- **为什么写**：2026-12-03 美国 NIH 提议要求受资助者在**向期刊投稿时**同步把手稿放到"合格预印本平台"，官方点名的四个是 **arXiv、bioRxiv、medRxiv、Research Square**。这是一个可以用来量我们覆盖度的目标，所以把"计划 vs 现状"写下来，而不是靠记忆。
- **证据分级**：🟢 = 今天从本仓代码/配置读出或实测；🟡 = 媒体/第三方转述，未取一手。

---

## 1. 政策驱动（🟡）

| 项 | 值 |
|:--|:--|
| 提议时间 | 2026-12-03（NIH 官网本机 403，以下数字为媒体口径） |
| 义务 | 投稿即发预印本；仅原创研究；不投期刊不强制；评审后修订版不强制 |
| 合格平台（初定） | **arXiv · bioRxiv · medRxiv · Research Square** |
| 基线 | 2024 年 8.5–10 万篇 NIH 资助论文中，仅 **19%** 发过预印本 |

工程解读：预印本**供给会变多**，且这四家成为任何"生物医学文献监控"工具的**事实覆盖规格**。

---

## 2. 两个注册表，两个含义（🟢，本文存在的理由）

| 注册表 | 位置 | 谁在用 | 现有键 |
|:--|:--|:--|:--|
| **检索适配器** | `hfpapers/sources.py:663` `SOURCE_CLASSES` | `search` 管线 | `hf_cli` `openreview` `pwc_api` `arxiv_api` `europepmc` `biorxiv` `medrxiv` |
| **摄取适配器** | `hfpapers/source_adapters/__init__.py:102` `SOURCE_REGISTRY` | `hfpclawer source-list` / `source-fetch` / `source-ingest` / `source-search` | `gh_ingest` |

2026-12-08 实测后果：

```
$ hfpclawer source-list
  · gh_ingest                      # 只有摄取适配器

$ hfpclawer source-search europepmc "CRISPR screen"
Unknown source 'europepmc'.        # docs/USAGE.md 里的旧示例跑不通
```

---

## 3. 与四个合格平台的覆盖矩阵

| 平台 | 检索适配器 | 检索能力 | 已注册 | 默认启用 | 结论 |
|:--|:--|:--|:--:|:--:|:--|
| **arXiv** | `arxiv_api` + 本地 FTS5 `arxiv_local` | 关键词 / 毫秒级 | ✅ | ✅ | 已覆盖 |
| **bioRxiv** | `biorxiv`（`BiorxivSource`） | **只有日期窗**，无关键词 | ✅ | ❌ | 部分 |
| **medRxiv** | `medrxiv`（同一类，`server="medrxiv"`） | 同上 | ✅ | ❌ | 部分 |
| **Research Square** | — | 端点存在，适配器不存在 | ❌ | ❌ | **缺口** |

- 日期窗限制是类 docstring 里写死的："These servers expose NO keyword search … Do not pretend this is a keyword source."
- 生物医学**预印本的关键词检索**实际走 **Europe PMC**（`EuropePmcSource`，覆盖 PubMed + PMC + 预印本）；它同样"已注册、未默认启用"。
- Research Square（🟢 今日实测）：`GET https://www.researchsquare.com/api/search?q=<kw>` → 200 JSON，`result.data[]` 含 `article_identity`（如 `rs-8466927`）、`title`、`authors`、`posted_at`、`doi_version`、`status`（如 `under-review`）、`article_type`、`url`，并有 `limit`/`offset`/`total` 分页。
  DOI 不在载荷里，但可构造：抓文章页的 `citation_doi` 得到 **`10.21203/rs.3.rs-<id>/v<ver>`**（已核一个样本）。
  ⚠️ 该 DOI 在探测时**尚未进入 Crossref**（`/works/…` 404，而页面可访问）⇒ 新条目的去重不能只靠 Crossref 反查。
  ⚠️ `/api/search` **无公开文档**（`api.researchsquare.com` 不解析）⇒ 当作不稳定面：包起来、形状变了就 `[]` + warning、并在 provenance 里记端点。

---

## 4. 计划 vs 现状

**计划**（`.hermes/plans/2026-09-11_193057-bio-source-expansion.md`，v0.17.1 → v0.18.0）：新增 Europe PMC 与 bioRxiv/medRxiv 两个**元数据源**，筛选口径锁定"诊断统计学 / 医疗软件架构"两条**可迁移方法论**线。

**现状**：适配器与测试都已落地，但**未启用**——tracked `config.yaml` 仍只启用 `hf_cli, pwc_api, openreview, arxiv_api`。按本仓自己的规矩（*Registration is not enablement*）这是正确行为，但意味着四家平台今天是 **1 家全覆盖、2 家部分、1 家完全没有**。

**从未计划**：Research Square（无适配器、无测试、无配置键）。

**Roadmap 里对应的一句**（`ROADMAP.md` → *Next*）："Wider coverage of the biological/biomedical literature, and cost accounting per run."

---

## 5. 缺口与验收判据

| # | 缺口 | 改法 | 机检判据 |
|:--|:--|:--|:--|
| **G1** | 两个注册表对用户不可见 | 文档写清（§2）+ 修 `docs/USAGE.md` 示例 | 示例可原样跑通；`source-list` 不再被当作"检索源清单" |
| **G2** | 无 Research Square 适配器 | 新增 `ResearchSquareSource`：关键词检索、`source="researchsquare"`、DOI 构造、`_get()` 重试、形状变则 `[]`+warning | 有录制载荷的 fixture 测试 + 非 200 跳过的 live smoke；去重落在 `doi` 键上 |
| **G3** | bioRxiv/medRxiv 无关键词路径 | 在 FEATURES/USAGE 写死：关键词走 Europe PMC，这两家是窗口扫描 | 文档出现该句；代码不再暗示关键词支持 |
| **G4** | `source-list` / `source-search` 指向另一注册表 | 命令改名（`ingest-source-*`）或新增 `search-source-list` | `--help` 里语义无歧义 |
| **G5** | 未文档化端点 = 无 provenance | 存 `source` + `retrieved_at` + 端点路径 | store 行能看到端点；形状变化只告警不崩 |

顺序：**G1 先于 G2**；G3 是一行文档改动，可以最先做。

---

## 6. 复现（本文所有读数）

```bash
hfpclawer source-list
hfpclawer source-search europepmc "CRISPR screen"
python -c "from hfpapers.config import load_config; print(load_config()['search']['enabled'])"
curl -s "https://www.researchsquare.com/api/search?q=crispr&limit=3" | head -c 400
curl -s "https://api.biorxiv.org/details/medrxiv/2026-12-01/2026-12-02/0" | head -c 400
```

## 7. 明确不做

- **抓 Research Square 全文**：覆盖 = 找到并识别，抓取是另一个（按站点的）问题。
- **镜像四家平台全语料**：窗口扫描 + 关键词检索才是目标形状。
- **把 NIH 名单当永久权威**：它是 2026-12 的提议，名单可能变；所以名单只出现在 §3 一张表里，便于一处修改。
