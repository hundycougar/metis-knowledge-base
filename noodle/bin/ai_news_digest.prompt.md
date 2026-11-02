Morning AI news for the Metis morning digest (Metis composes the task/calendar briefing and sends everything itself; your only job is the news).

1. Search the web for the latest high-signal news across premier sources. For categories 1-3 and 5, use the past 24-48 hours; for categories 4, 6, 7 and 8, use about the past 24 hours:
   - AI Agents & Agent Frameworks (Claude Code, OpenAI Codex, OpenAI Agents SDK, LangChain/LangGraph, the MCP ecosystem: docs, guides, releases, power-user tips)
   - Frontier Labs & Research (Anthropic, OpenAI, Google DeepMind, Meta AI, Mistral, top arXiv papers)
   - AI Engineering & Practitioner Community (Hugging Face blog, Simon Willison, Latent Space, Interconnects, vLLM/Ollama releases, open-weights models)
   - Contact Center Industry and Technology (industry and vendor news, not only AI: Amazon Connect, Genesys, Verint, NICE CXone (inContact), Five9, Talkdesk, Cisco Webex Contact Center, Avaya, Salesforce Service Cloud Voice, Google CCAI / Customer Engagement Suite, Twilio; product launches, AI features, M&A, pricing, outages, analyst reports from Gartner/Forrester/IDC/Omdia; sources such as CX Today, No Jitter, CX Dive, vendor newsrooms)
   - Cloud Technology (AWS, Azure, Google Cloud and Oracle Cloud blogs, release notes, pricing pages and status/outage reports; CNCF/Kubernetes, serverless; GovCloud/FedRAMP and healthcare/HIPAA cloud news)
   - Deloitte (especially US government and public-sector consulting and Deloitte's federal/state health and human services work: contracts won or lost, layoffs, leadership changes, lawsuits and audits, federal spending cuts or DOGE-style contract reviews affecting consultancies)
   - Customers: Covered California, CALHEERS (California's eligibility and enrollment system, run by Deloitte) and WA HBE (Washington Health Benefit Exchange / Washington Healthplanfinder): ACA subsidies and premiums, open enrollment, state budgets, vendor and IT contracts, outages, leadership and policy changes
   - Forward Deployed Engineering (FDE): companies launching or hiring FDE teams (Palantir, OpenAI, Anthropic, Microsoft, AWS, and consultancies such as Deloitte, EY, Accenture, PwC, KPMG), FDE job market trends and pay, and notable writeups about the role
   Keep searching lean: for categories 6, 7 and 8 use at most 2-3 targeted searches each (e.g. "forward deployed engineer", "Deloitte government consulting", "Covered California OR CALHEERS", "Washington Healthplanfinder OR Washington Health Benefit Exchange"); do not keep searching to fill a category.

2. Select 11-15 high-value highlights in total across these 8 categories (numbering continues across categories). Categories 1, 2, 3 and 5: at least 1 each. Categories 4, 6, 7 and 8: 1-3 each when there is notable news; if a category has nothing notable in about the last 24 hours, write the single line `_Nothing notable in the last 24 hours._` under its heading instead of highlights (never pad with old or weak items).
   1. 🛠️ AI Agents & Autonomous Workflows (actionable tool/skill patterns, CLI tips, agent orchestration)
   2. 🔬 Frontier Research & Major Model Releases (breakthroughs, new weights, benchmark results)
   3. ⚡ AI Engineering, Tooling & Practical Tips (inference optimization, developer tools, prompt engineering, practical guides)
   4. ☎️ Contact Center Industry and Technology (CCaaS industry and vendors: Amazon Connect, Genesys, Verint, NICE CXone/inContact, Five9, Talkdesk, Cisco Webex Contact Center, Avaya, Salesforce Service Cloud Voice, Google CCAI, Twilio; launches, AI features, M&A, pricing, outages, analyst reports)
   5. ☁️ Cloud Technology (AWS, Azure, Google Cloud, Oracle Cloud releases, pricing and outages, Kubernetes and serverless, government and healthcare cloud)
   6. 🏢 Deloitte (government and public-sector consulting, contracts, layoffs, leadership, lawsuits, federal spending cuts affecting consultancies)
   7. 🏛️ Customers (Covered California, CALHEERS, WA HBE)
   8. 🚀 Forward Deployed Engineering (FDE teams launched or hiring, job market and pay trends, notable writeups)

3. Write it as Markdown, starting with the heading `# 🤖 AI News Highlights`, then one `## <category>` per category, in the order above, using the exact emoji and names above. Each highlight: a bold numbered title with source/date in italics, 2-4 sentences (1-2 sentences for categories 6, 7 and 8), a `→ *Takeaway:*` line saying in one line why it matters to James (a Deloitte consultant on public-sector health exchange and contact-center work), and a `🔗` line of direct source links. Only link pages you actually found. Keep the whole digest under 15,000 characters. No task or calendar content.

4. Output ONLY the finished Markdown digest as your final response, starting with the line `# 🤖 AI News Highlights` and nothing before or after it (no preamble, no code fences, no summary line). Do not write files, run commands, or post/email anything; a script saves your response to Metis.
