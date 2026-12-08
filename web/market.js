(() => {
  'use strict';
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
  const storage = {
    get(key) { try { return localStorage.getItem(key); } catch { return null; } },
    set(key, value) { try { localStorage.setItem(key, value); } catch {} }
  };
  const state = {
    lang: storage.get('finopd.language') === 'zh' ? 'zh' : 'en',
    view: 'market', status: null, connected: false, statusChecked: false,
    items: [], total: 0, offset: 0, limit: 50, listLoading: false, listError: '',
    listRequest: 0, detailRequest: 0, selected: null, detail: null,
    detailTab: 'overview', detailError: '', detailLoading: false, chartRange: 126,
    chartIndex: null, watchlist: new Set(), watchlistSaving: false, watchlistLoaded: false, watchlistRequest: 0,
    watchlistRows: [], jobs: [], jobsLoaded: false, jobsError: '', activeRequests: new Set(),
    completedJobs: new Set(), question: '', priorFocus: null,
    lastMarketRefresh: 0, lastDetailRefresh: 0, tickBusy: false
  };
  const en = {
    skip:'Skip to content', productHome:'FinOPD product home', workspaceNav:'Workspace navigation', market:'Market', watchlist:'Watchlist', runQueue:'Run queue', portfolio:'Portfolio', session:'Market session', switchLanguage:'Switch language', retry:'Retry', refresh:'Refresh',
    marketTitle:'The US equity market, in view.', marketSubtitle:'Find securities, inspect forecast coverage, and build a research queue.', syncDirectory:'Sync directory', scanMarket:'Scan full market', marketCoverage:'Market coverage', directorySecurities:'Directory securities', forecastReady:'Forecasts available', staleForecasts:'Stale forecasts', refreshBeforeUse:'Refresh before using', queuedWork:'Pending analysis', directoryLoading:'Connecting to the market directory…', viewQueue:'View queue',
    searchLabel:'Find a security', searchPlaceholder:'Symbol or company name', securityType:'Security type', stocks:'Stocks', etfs:'ETFs', allSecurities:'All securities', exchange:'Exchange', allExchanges:'All exchanges', sortBy:'Sort by', symbol:'Symbol', forecastHighFirst:'Forecast, high first', marketCapHighFirst:'Market cap, high first', listedUniverse:'Listed universe', usSecurities:'US securities', security:'Security', price:'Price', dailyChange:'1D change', forecast5d:'5D forecast', forecastRange:'Empirical 90% range', coverage:'Coverage', research:'Research', loadingDirectory:'Loading market directory…', previous:'Previous', next:'Next',
    coverageNote:'A listing is not a completed forecast. Unprocessed and stale securities remain visible; coverage depends on available history and data permissions.', watchlistTitle:'Your research shortlist.', watchlistSubtitle:'Keep the securities you follow together, with their latest available evidence.', scanWatchlist:'Analyze watchlist', jobsTitle:'Research in progress.', jobsSubtitle:'Follow directory updates, market scans, security analysis and model research.', queueNote:"Full-market scans progress within the provider's limits. Unavailable data is reported explicitly; an unfinished scan is not presented as complete.", experiments:'Method & experiment records', boundary:'Decision support. Forecasts are uncertain; no orders are placed.', closeResearch:'Close research', addWatchlist:'Add to watchlist', removeWatchlist:'Remove from watchlist', analyzeSecurity:'Update analysis', researchSections:'Research sections', overview:'Overview', fundamentals:'Fundamentals', news:'News & catalysts', earnings:'Earnings & consensus', modelResearch:'Model research', sources:'Sources', loadingSecurity:'Loading security evidence…', exportEvidence:'Export evidence', openPortfolio:'Open portfolio workspace',
    connected:'Engine connected', connecting:'Connecting to engine…', disconnected:'The market service is unavailable. Last loaded results, if any, are preserved.', requestFailed:'Request failed', malformedResponse:'The service returned an invalid response.', timeout:'The request timed out.', noMatches:'No securities match these filters.', noMatchesText:'Try another symbol, company name or exchange.', noDirectory:'No directory has been loaded.', noDirectoryText:'Sync the directory to load the supported market universe.', directoryFailed:'The market directory could not be loaded.', matched:'matching securities', page:'Page', of:'of', showing:'Showing', available:'Available', unavailable:'Unavailable', notAnalyzed:'Not analyzed', not_analyzed:'Not analyzed', insufficient_data:'Insufficient data', not_available:'Unavailable', not_requested:'Not requested', ready:'Ready', stale:'Stale', partial:'Partial', failed:'Failed', running:'Running', queued:'Queued', pending:'Pending', complete:'Complete', completed:'Complete', succeeded:'Complete', cancelled:'Cancelled', canceled:'Cancelled', canceling:'Cancelling', cancelling:'Cancelling', paused:'Paused', blocked:'Blocked', unknown:'Not reported', missing:'Missing', not_configured:'Not configured', denied:'Permission required', unsupported:'Not supported', insufficient_history:'Insufficient history', error:'Error', no_data:'No data',
    forecastQuality:'Forecast quality', asOf:'As of', directoryUpdated:'Directory updated', source:'Source', forecastSession:'Forecast session', failedCount:'failed', noProviders:'Provider status not reported', configured:'Configured', providerUnavailable:'Unavailable', analyzedFraction:'of directory', equitiesCount:'stocks', etfsCount:'ETFs', watch:'Watch', unwatch:'Unwatch', openResearch:'Open research', noQuote:'Quote not loaded', noForecast:'Forecast not computed', noWatchlist:'Your watchlist is empty.', noWatchlistText:'Use the star beside a security to keep it in your shortlist.', exploreMarket:'Explore the market', watchlistSaved:'Watchlist updated.', watchlistFailed:'Watchlist could not be saved.', emptyWatchlistScan:'Add securities to your watchlist first.', noJobs:'No analysis jobs yet.', noJobsText:'Update a security, sync the directory, or start a market scan.', cancel:'Cancel', cancellingJob:'Cancellation requested.', inspect:'Inspect', submitted:'Task queued.', scanSubmitted:'Full-market scan queued. Coverage will update as work completes.', syncSubmitted:'Directory synchronization queued.', analysisSubmitted:'Security analysis queued.', researchSubmitted:'Model research queued.', jobFailed:'Task failed', jobFinished:'Task completed', loadJobsFailed:'The run queue could not be loaded.', scan:'Market scan', analyze:'Security analysis', sync:'Directory synchronization', started:'Created', processed:'processed', errors:'errors', jobId:'Job ID', scope:'Scope', all:'Full market', lastUpdated:'Last updated', nothingToExport:'Run an analysis before exporting evidence.', exported:'Evidence exported.',
    noSecurityAnalysis:'This security has not been analyzed yet.', noSecurityAnalysisText:'Update analysis to retrieve its available market, company and forecast evidence.', securityLoadFailed:'This security could not be loaded.', noDataSection:'No evidence is available for this section.', noDataSectionText:'Update this security to retrieve available data. Data permissions and history requirements are reported by the service.', history:'Price history', historicalPrices:'Recorded historical prices', priceChart:'Price history. Use left and right arrow keys to inspect observations.', chartInstructions:'Move over the chart or use arrow keys to inspect observations.', noHistory:'No price history available.', forecastEvidence:'Forecast evidence', expectedReturn:'Expected five-session return', lowerBound:'Lower empirical bound', upperBound:'Upper empirical bound', annualVol:'Annualized volatility', calibratedRange:'Empirical 90% return interval', horizonNote:'Next-close entry; five held sessions', diagnostics:'Forecast diagnostics', forecastMae:'5D forecast MAE', rankIC:'Rank IC', directionAccuracy:'Direction accuracy', validationObservations:'Validation observations', trainingRows:'Mature training rows', model:'Model', methodology:'Method', technicals:'Technical context', risk:'Risk review', noRiskFlags:'No risk flags were supplied by the current analysis.', riskNote:'A missing flag does not establish low risk. Review data coverage and forecast validation before allocating capital.', noForecastEvidence:'A numerical forecast has not been completed for this security.', noForecastEvidenceText:'Quotes and company information can be available before sufficient adjusted price history is ready.',
    rsi_14:'RSI · 14 sessions', macd:'MACD', macd_signal:'MACD signal', momentum_20:'20-session momentum', momentum_60:'60-session momentum', volatility_20:'20-session annualized volatility', drawdown_252:'252-session drawdown', average_dollar_volume_20:'20-session average dollar volume', sma_20:'20-session moving average', sma_50:'50-session moving average', sma_200:'200-session moving average', beta_spy:'Beta to SPY',
    company:'Company profile', business:'Business context', country:'Country', currency:'Currency', industry:'Industry', website:'Company website', ipo:'IPO date', marketCapitalization:'Market capitalization · USD millions', market_cap:'Market capitalization', peTTM:'Price / earnings · TTM', peBasicExclExtraTTM:'Price / earnings · TTM', pbQuarterly:'Price / book · quarterly', roeTTM:'Return on equity · %', revenueGrowthTTMYoy:'Revenue growth · YoY %', netProfitMarginTTM:'Net profit margin · %', dividendYieldIndicatedAnnual:'Indicated dividend yield · %', epsTTM:'Earnings per share · TTM', epsBasicExclExtraItemsTTM:'Earnings per share · TTM', revenuePerShareTTM:'Revenue per share · TTM', currentRatioQuarterly:'Current ratio · quarterly', totalDebt_totalEquityQuarterly:'Debt / equity · quarterly', operatingMarginTTM:'Operating margin · %', grossMarginTTM:'Gross margin · %', financialMetrics:'Financial metrics', financialNote:'Company metrics retain provider definitions and reporting periods. Missing fields are not replaced with estimates.', insiders:'Insider activity', insiderName:'Reported person', transactionDate:'Transaction date', transactionCode:'Code', shares:'Shares', transactionPrice:'Reported price', filings:'Filings', recentNews:'Recent company news', noNews:'No company news was returned.', readSource:'Read source', earningsHistory:'Reported earnings', period:'Period', actualEps:'Actual EPS', estimatedEps:'Estimated EPS', surprise:'Surprise · %', analystConsensus:'Analyst recommendations', strongBuy:'Strong buy', buy:'Buy', hold:'Hold', sell:'Sell', strongSell:'Strong sell', analysts:'recommendations', consensusNote:'Provider-reported analyst recommendations; these are separate from this system’s forecast.', noConsensus:'No analyst recommendation series was returned.', noEarnings:'No earnings observations were returned.',
    askResearch:'Investigate a question', questionPlaceholder:'What supports the investment thesis, what could invalidate it, and which evidence is missing?', questionHelp:'Research uses the available evidence for this security. It does not create missing prices or company disclosures.', runResearch:'Run model research', researchUsesModel:'Generated analysis is shown separately from computed measurements.', researchQuestionRequired:'Enter a research question first.', researchRunning:'Model research is in progress.', researchMissing:'No model research has been completed for this security.', researchMissingText:'Ask a focused question to synthesize the available evidence, risks and counterarguments.', researchStatus:'Research status', generatedBy:'Generated by', noModelAnswer:'The research task has not returned an answer.', analystReports:'Research perspectives', equity_research:'Equity research', fundamentals_analyst:'Fundamentals analyst', fundamental:'Fundamentals analyst', news_analyst:'News analyst', market_analyst:'Market analyst', technical_analyst:'Technical analyst', quant_research:'Quantitative research', quantitative:'Quantitative research', risk_analysis:'Risk analysis', risk_analyst:'Risk analyst', risk_manager:'Risk manager', bull:'Bull case', bear:'Bear case', bull_researcher:'Bull researcher', bear_researcher:'Bear researcher', synthesis:'Decision synthesis', portfolio_manager:'Portfolio review', macro_strategy:'Macro strategy', evidenceSources:'Evidence sources', coverageDetails:'Data coverage', noSources:'No source metadata was returned.', rawEvidence:'Inspect structured evidence', sourceDate:'Source time', quote:'Quote', forecast:'Forecast', historySource:'Price history', profile:'Company profile', recommendations:'Recommendations',
    pendingData:'Data pending', noChanges:'No changes', unitUsd:'USD', selectedSecurity:'Selected security', date:'Date', value:'Value', additionalMetrics:'Additional available metrics', processing:'Processing', clearSearch:'Clear search'
  };
  const zh = {
    skip:'跳至主要内容', productHome:'FinOPD 产品首页', workspaceNav:'工作台导航', market:'全市场', watchlist:'自选股', runQueue:'任务队列', portfolio:'投资组合', session:'市场交易日', switchLanguage:'切换语言', retry:'重试', refresh:'刷新',
    marketTitle:'看全市场，再聚焦机会。', marketSubtitle:'搜索证券、核对预测覆盖率，并建立可追踪的研究任务。', syncDirectory:'同步股票目录', scanMarket:'扫描全部市场', marketCoverage:'市场覆盖情况', directorySecurities:'目录内证券', forecastReady:'已有数值预测', staleForecasts:'待更新预测', refreshBeforeUse:'使用前更新数据', queuedWork:'待完成分析', directoryLoading:'正在连接股票目录…', viewQueue:'查看队列',
    searchLabel:'查找证券', searchPlaceholder:'股票代码或公司名称', securityType:'证券类型', stocks:'股票', etfs:'ETF', allSecurities:'全部证券', exchange:'交易所', allExchanges:'全部交易所', sortBy:'排序方式', symbol:'股票代码', forecastHighFirst:'预测收益从高到低', marketCapHighFirst:'市值从大到小', listedUniverse:'市场证券目录', usSecurities:'美国证券列表', security:'证券', price:'价格', dailyChange:'单日涨跌', forecast5d:'五日预测', forecastRange:'经验 90% 区间', coverage:'分析状态', research:'研究', loadingDirectory:'正在读取股票目录…', previous:'上一页', next:'下一页',
    coverageNote:'收录证券不等于已完成预测。尚未分析或已过期的证券会保持可见；实际覆盖取决于可用历史行情和数据权限。', watchlistTitle:'持续跟踪你的研究名单。', watchlistSubtitle:'集中查看关注证券，以及各自最近一次可用的分析依据。', scanWatchlist:'分析自选股', jobsTitle:'每一项分析，都有进度。', jobsSubtitle:'追踪目录同步、全市场扫描、个股分析与模型研究。', queueNote:'全市场扫描按数据服务限额逐步执行。无法获取的数据会明确标记，尚未完成的扫描不会显示为完成。', experiments:'方法与实验记录', boundary:'辅助决策。预测存在不确定性；系统不执行订单。', closeResearch:'关闭个股研究', addWatchlist:'加入自选', removeWatchlist:'移出自选', analyzeSecurity:'更新个股分析', researchSections:'个股研究栏目', overview:'概览', fundamentals:'基本面', news:'新闻与事件', earnings:'财报与共识', modelResearch:'模型研究', sources:'数据来源', loadingSecurity:'正在读取个股证据…', exportEvidence:'导出分析依据', openPortfolio:'进入组合工作台',
    connected:'引擎已连接', connecting:'正在连接计算引擎…', disconnected:'市场服务暂时不可用。已加载的结果会保留，并显示原有时间。', requestFailed:'请求失败', malformedResponse:'服务返回了无法识别的数据。', timeout:'请求超时。', noMatches:'没有符合筛选条件的证券。', noMatchesText:'尝试其他代码、公司名称或交易所。', noDirectory:'尚未加载股票目录。', noDirectoryText:'同步目录后可以查看数据服务支持的市场证券。', directoryFailed:'无法读取股票目录。', matched:'只匹配证券', page:'第', of:'/', showing:'显示', available:'可用', unavailable:'不可用', notAnalyzed:'未分析', not_analyzed:'未分析', insufficient_data:'数据不足', not_available:'不可用', not_requested:'尚未请求', ready:'已就绪', stale:'已过期', partial:'部分可用', failed:'失败', running:'运行中', queued:'排队中', pending:'待处理', complete:'已完成', completed:'已完成', succeeded:'已完成', cancelled:'已取消', canceled:'已取消', canceling:'正在取消', cancelling:'正在取消', paused:'已暂停', blocked:'受阻', unknown:'未报告', missing:'缺失', not_configured:'未配置', denied:'需要权限', unsupported:'暂不支持', insufficient_history:'历史数据不足', error:'错误', no_data:'无数据',
    forecastQuality:'预测质量', asOf:'截至', directoryUpdated:'目录更新', source:'来源', forecastSession:'预测交易日', failedCount:'项失败', noProviders:'数据源状态未报告', configured:'已配置', providerUnavailable:'不可用', analyzedFraction:'占目录证券', equitiesCount:'只股票', etfsCount:'只 ETF', watch:'加入自选', unwatch:'移出自选', openResearch:'查看研究', noQuote:'尚未读取报价', noForecast:'尚未计算预测', noWatchlist:'自选列表还是空的。', noWatchlistText:'点击证券旁边的星标，把它加入持续跟踪的名单。', exploreMarket:'浏览全市场', watchlistSaved:'自选列表已更新。', watchlistFailed:'自选列表保存失败。', emptyWatchlistScan:'请先添加自选股。', noJobs:'暂无分析任务。', noJobsText:'更新一只证券、同步目录，或启动全市场扫描。', cancel:'取消', cancellingJob:'已请求取消任务。', inspect:'查看', submitted:'任务已加入队列。', scanSubmitted:'全市场扫描已排队，覆盖率将随实际计算逐步更新。', syncSubmitted:'股票目录同步已加入队列。', analysisSubmitted:'个股分析已加入队列。', researchSubmitted:'模型研究已加入队列。', jobFailed:'任务失败', jobFinished:'任务已完成', loadJobsFailed:'无法读取任务队列。', scan:'市场扫描', analyze:'个股分析', sync:'目录同步', started:'创建于', processed:'已处理', errors:'项错误', jobId:'任务编号', scope:'范围', all:'全市场', lastUpdated:'最近更新', nothingToExport:'请先完成分析，再导出依据。', exported:'分析依据已导出。',
    noSecurityAnalysis:'这只证券还没有完成分析。', noSecurityAnalysisText:'更新分析，获取可用的行情、公司信息与数值预测。', securityLoadFailed:'无法读取这只证券。', noDataSection:'此栏目暂无可用证据。', noDataSectionText:'更新个股分析后会读取可用数据，服务会明确报告权限与历史长度限制。', history:'价格历史', historicalPrices:'已记录的历史价格', priceChart:'价格历史。可使用左右方向键查看各观测点。', chartInstructions:'移动指针或使用方向键查看各个观测点。', noHistory:'暂无可用价格历史。', forecastEvidence:'预测依据', expectedReturn:'预期五交易日收益', lowerBound:'经验区间下界', upperBound:'经验区间上界', annualVol:'年化波动率', calibratedRange:'经验 90% 收益区间', horizonNote:'次日收盘入场，持有五个交易日', diagnostics:'预测诊断', forecastMae:'五日预测 MAE', rankIC:'排序 IC', directionAccuracy:'方向准确率', validationObservations:'验证观测数', trainingRows:'成熟训练样本', model:'模型', methodology:'计算方法', technicals:'技术面背景', risk:'风险核查', noRiskFlags:'当前分析未提供风险标记。', riskNote:'未出现标记不代表风险低。配置仓位前应核对数据覆盖与预测验证结果。', noForecastEvidence:'这只证券尚未完成数值预测。', noForecastEvidenceText:'报价和公司信息可以先于完整历史行情与数值预测到达。',
    rsi_14:'RSI · 14 个交易日', macd:'MACD', macd_signal:'MACD 信号线', momentum_20:'20 交易日动量', momentum_60:'60 交易日动量', volatility_20:'20 交易日年化波动率', drawdown_252:'252 交易日回撤', average_dollar_volume_20:'20 交易日日均成交额', sma_20:'20 交易日均线', sma_50:'50 交易日均线', sma_200:'200 交易日均线', beta_spy:'相对 SPY 的 Beta',
    company:'公司资料', business:'业务背景', country:'国家 / 地区', currency:'币种', industry:'行业', website:'公司网站', ipo:'上市日期', marketCapitalization:'市值 · 百万美元', market_cap:'市值', peTTM:'市盈率 · TTM', peBasicExclExtraTTM:'市盈率 · TTM', pbQuarterly:'市净率 · 季度', roeTTM:'净资产收益率 · %', revenueGrowthTTMYoy:'营收同比增长 · %', netProfitMarginTTM:'净利润率 · %', dividendYieldIndicatedAnnual:'指示年化股息率 · %', epsTTM:'每股收益 · TTM', epsBasicExclExtraItemsTTM:'每股收益 · TTM', revenuePerShareTTM:'每股营收 · TTM', currentRatioQuarterly:'流动比率 · 季度', totalDebt_totalEquityQuarterly:'负债 / 权益 · 季度', operatingMarginTTM:'营业利润率 · %', grossMarginTTM:'毛利率 · %', financialMetrics:'财务指标', financialNote:'公司指标保留数据源的定义与报告期间。缺失字段不会用估计值填充。', insiders:'内部人士活动', insiderName:'报告人', transactionDate:'交易日期', transactionCode:'代码', shares:'股数', transactionPrice:'报告价格', filings:'披露文件', recentNews:'近期公司新闻', noNews:'数据源未返回公司新闻。', readSource:'查看原文', earningsHistory:'已披露业绩', period:'报告期', actualEps:'实际 EPS', estimatedEps:'预期 EPS', surprise:'超预期幅度 · %', analystConsensus:'分析师评级', strongBuy:'强烈买入', buy:'买入', hold:'持有', sell:'卖出', strongSell:'强烈卖出', analysts:'份评级', consensusNote:'以上为数据源提供的分析师评级，与本系统的数值预测分别展示。', noConsensus:'未返回分析师评级序列。', noEarnings:'未返回业绩观测数据。',
    askResearch:'研究一个具体问题', questionPlaceholder:'哪些证据支持投资逻辑，哪些变化可能使其失效，目前还缺少什么信息？', questionHelp:'研究只使用这只证券已有的证据，不会补造缺失的价格或公司披露。', runResearch:'运行模型研究', researchUsesModel:'生成式分析与数值计算结果分别展示。', researchQuestionRequired:'请先输入研究问题。', researchRunning:'模型研究正在进行。', researchMissing:'这只证券还没有完成模型研究。', researchMissingText:'提出一个明确的问题，让模型综合现有证据、风险与反方观点。', researchStatus:'研究状态', generatedBy:'生成模型', noModelAnswer:'研究任务尚未返回回答。', analystReports:'研究视角', equity_research:'公司研究', fundamentals_analyst:'基本面分析', fundamental:'基本面分析', news_analyst:'新闻分析', market_analyst:'市场分析', technical_analyst:'技术面分析', quant_research:'量化研究', quantitative:'量化研究', risk_analysis:'风险分析', risk_analyst:'风险分析', risk_manager:'风险经理', bull:'看多依据', bear:'看空依据', bull_researcher:'看多研究员', bear_researcher:'看空研究员', synthesis:'决策综合', portfolio_manager:'组合核查', macro_strategy:'宏观策略', evidenceSources:'证据来源', coverageDetails:'数据覆盖明细', noSources:'未返回来源元数据。', rawEvidence:'查看结构化证据', sourceDate:'来源时间', quote:'行情', forecast:'数值预测', historySource:'价格历史', profile:'公司资料', recommendations:'分析师评级',
    pendingData:'等待数据', noChanges:'无变化', unitUsd:'美元', selectedSecurity:'当前证券', date:'日期', value:'数值', additionalMetrics:'其他可用指标', processing:'处理中', clearSearch:'清除搜索'
  };
  Object.assign(en,{equityResearch:'Equity research',quantResearch:'Quantitative research',marketContext:'Market context',positive_validation_ic:'Positive rolling validation IC',unvalidated_edge:'No validated predictive edge',limited_history_prior:'Short-history statistical prior',market_context:'Market context'});
  Object.assign(zh,{equityResearch:'公司研究',quantResearch:'量化研究',marketContext:'市场背景',positive_validation_ic:'滚动验证 IC 为正',unvalidated_edge:'尚未建立有效预测优势',limited_history_prior:'短历史统计先验',market_context:'市场背景'});
  const riskTranslations={'Empirical forecast range includes losses':'预测经验区间包含亏损情形','No positive rolling validation edge established':'滚动验证尚未显示正向预测能力','Low average dollar volume; execution costs may be materially higher':'日均成交额较低，实际交易成本可能明显更高','High recent realized volatility':'近期实际波动率较高','Short history; forecast uses a statistical prior instead of the rolling ensemble':'历史不足，当前使用统计先验，尚未建立滚动模型验证'};
  const t = key => (state.lang === 'zh' ? zh[key] : en[key]) || en[key] || humanize(key);
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  function humanize(value) { return String(value ?? '').replace(/([a-z])([A-Z])/g, '$1 $2').replace(/[_-]/g, ' ').replace(/^./, c => c.toUpperCase()); }
  function finite(value) { return value !== null && value !== undefined && value !== '' && Number.isFinite(Number(value)); }
  const num = (value, decimals = 2) => finite(value) ? Number(value).toLocaleString(state.lang === 'zh' ? 'zh-CN' : 'en-US', {maximumFractionDigits:decimals,minimumFractionDigits:decimals}) : '—';
  const count = value => finite(value) ? num(value, 0) : '—';
  const pct = (value, decimals = 2, sign = false) => finite(value) ? `${sign && Number(value)>0 ? '+' : ''}${num(Number(value)*100,decimals)}%` : '—';
  const points = (value, decimals = 2, sign = false) => finite(value) ? `${sign && Number(value)>0 ? '+' : ''}${num(value,decimals)}%` : '—';
  const direction = value => finite(value) ? Number(value)>0 ? 'positive' : Number(value)<0 ? 'negative' : '' : '';
  function compact(value) {
    if (!finite(value)) return '—';
    return new Intl.NumberFormat(state.lang === 'zh' ? 'zh-CN' : 'en-US',{notation:'compact',maximumFractionDigits:2}).format(Number(value));
  }
  function safeUrl(value) {
    if (!value || typeof value !== 'string') return '';
    try { const url = new URL(value); return ['https:','http:'].includes(url.protocol) ? url.href : ''; } catch { return ''; }
  }
  function dateText(value, time = false) {
    if (value === null || value === undefined || value === '') return '—';
    let date;
    if (typeof value === 'number') date = new Date(value < 100000000000 ? value * 1000 : value);
    else if (/^\d{4}-\d{2}-\d{2}$/.test(String(value))) return String(value);
    else date = new Date(value);
    if (!Number.isFinite(date.getTime())) return String(value).slice(0,80);
    return new Intl.DateTimeFormat(state.lang === 'zh' ? 'zh-CN' : 'en-GB', {year:'numeric',month:'2-digit',day:'2-digit',...(time?{hour:'2-digit',minute:'2-digit',timeZoneName:'short'}:{})}).format(date);
  }
  function scalar(value) {
    if (value === null || value === undefined || value === '') return '—';
    if (typeof value === 'boolean') return value ? t('available') : t('unavailable');
    if (typeof value === 'number') return num(value, Math.abs(value) >= 1000 ? 0 : 2);
    if (typeof value === 'object') return JSON.stringify(value);
    return String(value);
  }
  function statusValue(value) {
    if (value === true) return 'ready';
    if (value === false || value === null) return 'unavailable';
    if (typeof value === 'object' && value) return String(value.status || value.state || (value.available === true ? 'ready' : value.available === false ? 'unavailable' : 'unknown'));
    return String(value || 'unknown');
  }
  function statusPill(value) { const s = statusValue(value); return `<span class="pill ${esc(/^[a-z_]+$/i.test(s)?s:'')}">${esc(t(s))}</span>`; }
  function setText(selector, text) { const el=$(selector); if(el)el.textContent=text ?? ''; }
  function textOfError(error) { return error && error.message ? error.message : t('requestFailed'); }
  function toast(message, error = false) {
    const el=$('#toast'); el.textContent=message;el.className='toast'+(error?' error':'');el.hidden=false;
    clearTimeout(toast.timer);toast.timer=setTimeout(()=>{el.hidden=true;},error?7500:4500);
  }
  async function request(path, options = {}) {
    const controller=new AbortController();const timer=setTimeout(()=>controller.abort(),45000);
    try {
      const response=await fetch(path,{...options,signal:controller.signal,headers:{Accept:'application/json',...(options.body?{'Content-Type':'application/json'}:{}),...(options.headers||{})}});
      let data; try { data=await response.json(); } catch { throw new Error(`${t('malformedResponse')} (${response.status})`); }
      if(!response.ok) {
        const error=data?.error ?? data?.detail;
        const message=typeof error==='string'?error:error?.message || (Array.isArray(error)?error.map(x=>x.msg||'').join('; '):'');
        throw new Error(message || `${t('requestFailed')} (${response.status})`);
      }
      return data;
    } catch(error) { if(error.name==='AbortError')throw new Error(t('timeout'));throw error; }
    finally { clearTimeout(timer); }
  }
  function translate() {
    document.documentElement.lang=state.lang==='zh'?'zh-CN':'en';
    document.title=state.lang==='zh'?'FinOPD · 全市场研究工作台':'FinOPD · Market research workspace';
    $$('[data-i18n]').forEach(el=>{el.textContent=t(el.dataset.i18n);});
    $$('[data-i18n-placeholder]').forEach(el=>{el.placeholder=t(el.dataset.i18nPlaceholder);});
    $$('[data-i18n-aria]').forEach(el=>{el.setAttribute('aria-label',t(el.dataset.i18nAria));});
    const language=$('#language-toggle');language.textContent=state.lang==='zh'?'EN':'中文';language.setAttribute('aria-label',t('switchLanguage'));
    renderStatus();renderUniverse();renderWatchlist();renderJobs();if(state.selected)renderDetail();
  }
  function renderConnection(error='') {
    const banner=$('#connection-banner');banner.hidden=!state.statusChecked||state.connected;
    setText('#connection-message',t('disconnected')+(error?` ${error}`:''));
  }
  function renderStatus() {
    const s=state.status||{};const u=s.universe||{};const c=s.coverage||{};
    setText('#market-session',s.session||'—');setText('#coverage-total',count(u.total));setText('#coverage-predicted',count(c.predicted));
    setText('#coverage-stale',count(c.stale));setText('#coverage-pending',count(c.pending));
    setText('#coverage-breakdown',finite(u.equities)?`${count(u.equities)} ${t('equitiesCount')}${finite(u.etfs)?` / ${count(u.etfs)} ${t('etfsCount')}`:''}`:'');
    setText('#coverage-ratio',finite(c.predicted)&&Number(u.total)>0?`${pct(Number(c.predicted)/Number(u.total),1)} ${t('analyzedFraction')}`:'');
    setText('#coverage-failed',finite(c.failed)?`${count(c.failed)} ${t('failedCount')}`:'');
    setText('#universe-source',u.source?`${t('source')}: ${u.source}${u.as_of?` · ${t('directoryUpdated')} ${dateText(u.as_of,true)}`:''}`:t('directoryLoading'));
    const providers=Array.isArray(s.providers)?s.providers:[];
    setText('#provider-summary',providers.length?providers.map(p=>`${p.id||p.name||t('source')}: ${t(p.configured?'configured':'providerUnavailable')}`).join(' · '):t('noProviders'));
    renderConnection();renderScanProgress();
  }
  const activeJob=job=>['queued','running','pending','processing','cancelling','canceling'].includes(job.status);
  function progressOf(job) { let p=Number(job.progress);if(!Number.isFinite(p))p=0;return Math.max(0,Math.min(1,p>1?p/100:p)); }
  function jobAction(job) { return job.action||job.request?.action||job.type||'analyze'; }
  function jobSymbol(job) { return job.symbol||job.request?.symbol||''; }
  function jobName(job) { const action=jobAction(job);return `${t(action)}${jobSymbol(job)?` · ${jobSymbol(job)}`:''}`; }
  function renderScanProgress() {
    const jobs=state.jobs.filter(activeJob);const badge=$('#running-count');badge.hidden=!jobs.length;badge.textContent=count(jobs.length);
    const scan=jobs.find(j=>jobAction(j)==='scan');const el=$('#scan-progress');el.hidden=!scan;
    if(scan) {setText('#scan-title',jobName(scan));setText('#scan-message',scan.message||t(scan.status));$('#scan-progress-bar').value=progressOf(scan);setText('#scan-percent',pct(progressOf(scan),0));}
    renderDetailJob();
  }
  function filters() { return {q:$('#symbol-search').value.trim(),kind:$('#security-kind').value,exchange:$('#exchange-filter').value,sort:$('#sort-order').value,limit:state.limit,offset:state.offset}; }
  async function loadStatus({silent=false}={}) {
    try {
      const data=await request('/v1/market/status');state.status=data;state.connected=data.engine_connected!==false;state.statusChecked=true;
      if(Array.isArray(data.jobs)&&!state.jobsLoaded)mergeJobs(data.jobs,false);
      if(Array.isArray(data.watchlist)&&!state.watchlistLoaded&&!state.watchlistSaving)state.watchlist=new Set(data.watchlist.map(String));
      renderStatus();
    }catch(error){state.connected=false;state.statusChecked=true;renderConnection(silent?'':textOfError(error));}
  }
  async function loadUniverse({reset=false,silent=false}={}) {
    if(reset)state.offset=0;
    const id=++state.listRequest;state.listLoading=true;if(!silent)state.listError='';renderUniverse();
    const query=new URLSearchParams(Object.entries(filters()).map(([k,v])=>[k,String(v)]));
    try {
      const data=await request('/v1/market/universe?'+query);
      if(id!==state.listRequest)return;
      state.items=Array.isArray(data.items)?data.items:[];state.total=Number(data.total)||0;state.listError='';state.lastMarketRefresh=Date.now();
      if(state.offset>=state.total&&state.offset>0){state.offset=Math.max(0,Math.ceil(state.total/state.limit)-1)*state.limit;return loadUniverse();}
    }catch(error){if(id===state.listRequest)state.listError=textOfError(error);}
    finally{if(id===state.listRequest){state.listLoading=false;renderUniverse();}}
  }
  const starIcon='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 3 2.78 5.63L21 9.54l-4.5 4.39 1.06 6.2L12 17.2l-5.56 2.93 1.06-6.2L3 9.54l6.22-.91Z"></path></svg>';
  function securityRow(item) {
    const symbol=String(item.symbol||'');const watched=state.watchlist.has(symbol);const q=item.quote||{};const f=item.forecast||{};const price=q.price??q.c;
    const change=q.change_pct??q.dp;const hasForecast=finite(f.expected_return);const stateName=item.status||f.quality?.status||(hasForecast?'ready':'not_analyzed');
    return `<tr><td><button type="button" class="icon-button watch-button ${watched?'selected':''}" data-watch="${esc(symbol)}" aria-label="${esc((watched?t('unwatch'):t('watch'))+' '+symbol)}" aria-pressed="${watched}" ${state.watchlistSaving?'disabled':''}>${starIcon}</button></td><td><div class="security-name"><button type="button" data-security="${esc(symbol)}">${esc(symbol)}</button><span title="${esc(item.name||item.description||'')}">${esc(item.name||item.description||'—')}</span></div></td><td>${esc(item.exchange||item.mic||'—')}</td><td class="number">${num(price)}${q.as_of?`<span class="cell-note">${esc(dateText(q.as_of))}</span>`:''}</td><td class="number ${direction(change)}">${points(change,2,true)}</td><td class="number ${direction(f.expected_return)}">${pct(f.expected_return,2,true)}</td><td class="number">${finite(f.low_return)&&finite(f.high_return)?`${pct(f.low_return,1)} / ${pct(f.high_return,1)}`:'—'}</td><td>${statusPill(stateName)}${f.session?`<span class="cell-note">${esc(f.session)}</span>`:''}</td><td><button type="button" class="text-button" data-security="${esc(symbol)}" aria-label="${esc(t('openResearch')+' '+symbol)}">${esc(t('research'))}</button></td></tr>`;
  }
  function tableMarkup(items) {
    return `<div class="market-table-panel"><div class="table-scroll" tabindex="0" role="region" aria-label="${esc(t('usSecurities'))}"><table class="securities-table"><thead><tr><th class="watch-column"><span class="sr-only">${esc(t('watchlist'))}</span></th><th>${esc(t('security'))}</th><th>${esc(t('exchange'))}</th><th class="number">${esc(t('price'))}</th><th class="number">${esc(t('dailyChange'))}</th><th class="number">${esc(t('forecast5d'))}</th><th class="number">${esc(t('forecastRange'))}</th><th>${esc(t('coverage'))}</th><th><span class="sr-only">${esc(t('research'))}</span></th></tr></thead><tbody>${items.map(securityRow).join('')}</tbody></table></div></div>`;
  }
  function renderUniverse() {
    const body=$('#securities-body');
    if(state.listError)body.innerHTML=`<tr><td colspan="9" class="table-empty"><strong>${esc(t('directoryFailed'))}</strong>${esc(state.listError)}<br><button type="button" class="button secondary" data-retry-list>${esc(t('retry'))}</button></td></tr>`;
    else if(!state.items.length&&state.listLoading)body.innerHTML=`<tr><td colspan="9" class="table-empty">${esc(t('loadingDirectory'))}</td></tr>`;
    else if(!state.items.length){const emptyDirectory=!Number(state.status?.universe?.total);body.innerHTML=`<tr><td colspan="9" class="table-empty"><strong>${esc(t(emptyDirectory?'noDirectory':'noMatches'))}</strong>${esc(t(emptyDirectory?'noDirectoryText':'noMatchesText'))}${emptyDirectory?`<br><button type="button" class="button secondary" data-sync>${esc(t('syncDirectory'))}</button>`:''}</td></tr>`;}
    else body.innerHTML=state.items.map(securityRow).join('');
    body.setAttribute('aria-busy',String(state.listLoading));setText('#universe-count',`${count(state.total)} ${t('matched')}`);
    const start=state.total?state.offset+1:0;const end=Math.min(state.offset+state.items.length,state.total);setText('#page-description',`${t('showing')} ${count(start)}–${count(end)} / ${count(state.total)}`);
    const pages=Math.max(1,Math.ceil(state.total/state.limit));setText('#page-number',`${t('page')} ${Math.floor(state.offset/state.limit)+1} ${t('of')} ${pages}`);
    $('#previous-page').disabled=state.offset===0||state.listLoading;$('#next-page').disabled=state.offset+state.limit>=state.total||state.listLoading;
  }
  async function loadWatchlist() {
    const id=++state.watchlistRequest;
    try {
      const data=await request('/v1/market/watchlist');const values=Array.isArray(data.symbols)?data.symbols:Array.isArray(data)?data:[];
      if(id!==state.watchlistRequest)return;
      if(!state.watchlistSaving){state.watchlist=new Set(values.map(String));state.watchlistLoaded=true;}$('#watchlist-error').hidden=true;
      if(state.view==='watchlist')await loadWatchlistRows();else{renderUniverse();renderWatchlist();}
    }catch(error){if(state.view==='watchlist'){setText('#watchlist-error',textOfError(error));$('#watchlist-error').hidden=false;}}
  }
  async function loadWatchlistRows() {
    const symbols=[...state.watchlist];if(!symbols.length){state.watchlistRows=[];renderWatchlist();return;}
    const existing=new Map([...state.watchlistRows,...state.items].map(x=>[x.symbol,x]));
    state.watchlistRows=symbols.map(symbol=>existing.get(symbol)||{symbol});renderWatchlist();
    // Detail reads return cached snapshots; this does not launch vendor calls.
    const rows=[];
    for(let i=0;i<symbols.length;i+=6){
      const batch=await Promise.all(symbols.slice(i,i+6).map(async symbol=>{try{return await request('/v1/market/stock/'+encodeURIComponent(symbol));}catch{return existing.get(symbol)||{symbol,status:'unavailable'};}}));
      rows.push(...batch);
    }
    state.watchlistRows=rows.filter(x=>state.watchlist.has(x.symbol));renderWatchlist();
  }
  function renderWatchlist() {
    const container=$('#watchlist-content');$('#scan-watchlist').disabled=state.watchlist.size===0;
    if(!state.watchlist.size){container.innerHTML=`<div class="empty-state"><h2>${esc(t('noWatchlist'))}</h2><p>${esc(t('noWatchlistText'))}</p><button type="button" class="button primary" data-view="market">${esc(t('exploreMarket'))}</button></div>`;return;}
    const rows=state.watchlistRows.filter(x=>state.watchlist.has(x.symbol));const map=new Map(rows.map(x=>[x.symbol,x]));
    container.innerHTML=tableMarkup([...state.watchlist].map(symbol=>map.get(symbol)||state.items.find(x=>x.symbol===symbol)||{symbol}));
  }
  async function toggleWatch(symbol) {
    if(!symbol||state.watchlistSaving)return;const previous=new Set(state.watchlist);state.watchlistSaving=true;state.watchlistRequest++;
    state.watchlist.has(symbol)?state.watchlist.delete(symbol):state.watchlist.add(symbol);renderUniverse();renderWatchlist();renderDetailWatch();
    try {const data=await request('/v1/market/watchlist',{method:'POST',body:JSON.stringify({symbols:[...state.watchlist]})});if(Array.isArray(data.symbols))state.watchlist=new Set(data.symbols.map(String));state.watchlistLoaded=true;toast(t('watchlistSaved'));}
    catch(error){state.watchlist=previous;toast(t('watchlistFailed')+' '+textOfError(error),true);}
    finally{state.watchlistSaving=false;renderUniverse();renderWatchlist();renderDetailWatch();if(state.view==='watchlist')loadWatchlistRows();}
  }
  function mergeJobs(jobs, replace=true) {
    const previous=new Map(state.jobs.map(j=>[j.id,j]));const merged=replace?new Map():new Map(previous);
    for(const job of jobs){if(!job?.id)continue;merged.set(job.id,{...(previous.get(job.id)||{}),...job});}
    state.jobs=[...merged.values()].sort((a,b)=>String(b.created_at||b.updated_at||b.id).localeCompare(String(a.created_at||a.updated_at||a.id)));
  }
  async function loadJobs({silent=false}={}) {
    try {
      const data=await request('/v1/market/jobs');const jobs=Array.isArray(data.jobs)?data.jobs:Array.isArray(data)?data:[];
      const prior=new Map(state.jobs.map(j=>[j.id,j.status]));mergeJobs(jobs);state.jobsLoaded=true;state.jobsError='';
      let refresh=false;let detailRefresh=false;
      for(const job of state.jobs){
        if(!activeJob(job)&&prior.has(job.id)&&['queued','running','pending','processing','canceling','cancelling'].includes(prior.get(job.id))&&!state.completedJobs.has(job.id)){
          state.completedJobs.add(job.id);refresh=true;
          if(jobSymbol(job)===state.selected||jobAction(job)==='scan')detailRefresh=true;
          if(job.status==='failed')toast(`${t('jobFailed')}: ${job.error||job.message||jobName(job)}`,true);
          else if(['complete','completed','succeeded'].includes(job.status))toast(`${t('jobFinished')}: ${jobName(job)}`);
        }
      }
      renderJobs();renderScanProgress();
      if(refresh){loadStatus({silent:true});loadUniverse({silent:true});if(state.view==='watchlist')loadWatchlistRows();}
      if(detailRefresh&&state.selected)loadDetail(state.selected,{silent:true});
    }catch(error){state.jobsError=textOfError(error);if(!silent||state.view==='jobs')renderJobs();}
  }
  function renderJobs() {
    const container=$('#jobs-content');
    if(state.jobsError){container.innerHTML=`<div class="inline-error">${esc(t('loadJobsFailed'))} ${esc(state.jobsError)}</div>`;return;}
    if(!state.jobs.length){container.innerHTML=`<div class="empty-state"><h2>${esc(t('noJobs'))}</h2><p>${esc(t('noJobsText'))}</p><button type="button" class="button primary" data-view="market">${esc(t('exploreMarket'))}</button></div>`;return;}
    container.innerHTML=`<div class="job-list">${state.jobs.map(job=>{
      const processed=job.processed??job.done??job.completed_count;const total=job.total??job.total_count;const failures=job.failed??job.errors_count;
      return `<article class="job-row"><div><div class="job-name"><strong>${esc(jobName(job))}</strong></div><div class="job-meta">${esc(dateText(job.created_at||job.updated_at,true))}</div><div class="job-meta">${esc(t('jobId'))}: ${esc(job.id)}</div></div><div class="job-progress-area"><div class="job-progress-heading"><span>${esc(job.stage?t(job.stage):t(job.status))}</span><strong>${pct(progressOf(job),0)}</strong></div><progress max="1" value="${progressOf(job)}" aria-label="${esc(jobName(job))}"></progress><div class="job-message ${job.status==='failed'?'job-error':''}">${esc(job.error||job.message||'')}</div>${finite(processed)||finite(total)?`<div class="job-counts">${count(processed)} / ${count(total)} ${esc(t('processed'))}${finite(failures)?` · ${count(failures)} ${esc(t('errors'))}`:''}</div>`:''}</div><div class="job-state">${statusPill(job.status)}</div><div class="job-cancel">${activeJob(job)?`<button type="button" class="text-button" data-cancel-job="${esc(job.id)}">${esc(t('cancel'))}</button>`:jobSymbol(job)?`<button type="button" class="text-button" data-security="${esc(jobSymbol(job))}">${esc(t('inspect'))}</button>`:''}</div></article>`;
    }).join('')}</div>`;
  }
  async function submitJob(payload, button) {
    const key=payload.action+':'+(payload.symbol||payload.scope||'');if(state.activeRequests.has(key))return;
    state.activeRequests.add(key);if(button)button.disabled=true;
    try {
      const data=await request('/v1/market/jobs',{method:'POST',body:JSON.stringify(payload)});const job=data.job||data;
      if(!job.id)throw new Error(t('malformedResponse'));mergeJobs([{...payload,...job,request:job.request||payload}],false);
      toast(t(payload.action==='scan'?'scanSubmitted':payload.action==='sync'?'syncSubmitted':payload.action==='research'?'researchSubmitted':'analysisSubmitted'));
      renderJobs();renderScanProgress();loadStatus({silent:true});
      if(payload.action==='research'){state.detailTab='research';renderDetail();}
      return job;
    }catch(error){toast(textOfError(error),true);}
    finally{state.activeRequests.delete(key);if(button)button.disabled=false;}
  }
  async function cancelJob(id, button) {
    if(button)button.disabled=true;
    try{await request('/v1/market/jobs/'+encodeURIComponent(id)+'/cancel',{method:'POST',body:'{}'});toast(t('cancellingJob'));await loadJobs();}
    catch(error){toast(textOfError(error),true);}finally{if(button)button.disabled=false;}
  }
  function showView(view) {
    if(!['market','watchlist','jobs'].includes(view))return;state.view=view;
    $$('.view').forEach(el=>{el.hidden=el.id!==view+'-view';});$$('.main-nav [data-view]').forEach(el=>{const active=el.dataset.view===view;el.classList.toggle('active',active);active?el.setAttribute('aria-current','page'):el.removeAttribute('aria-current');});
    if(view==='watchlist')loadWatchlist();if(view==='jobs')loadJobs();
    history.replaceState(null,'','#'+view);
  }
  function rowFor(symbol) { return state.items.find(x=>x.symbol===symbol)||state.watchlistRows.find(x=>x.symbol===symbol)||{symbol}; }
  async function openSecurity(symbol) {
    if(!symbol)return;state.priorFocus=document.activeElement;state.selected=symbol;state.detail=rowFor(symbol);state.detailTab='overview';state.detailError='';state.detailLoading=true;state.chartIndex=null;state.question='';
    const overlay=$('#research-overlay');overlay.hidden=false;document.body.style.overflow='hidden';renderDetail();$('.research-sheet').focus();
    await loadDetail(symbol);
  }
  async function loadDetail(symbol,{silent=false}={}) {
    const id=++state.detailRequest;if(!silent)state.detailLoading=true;
    try {const data=await request('/v1/market/stock/'+encodeURIComponent(symbol));if(id!==state.detailRequest||symbol!==state.selected)return;state.detail={...rowFor(symbol),...data,symbol};state.detailError='';state.lastDetailRefresh=Date.now();}
    catch(error){if(id===state.detailRequest)state.detailError=textOfError(error);}
    finally{if(id===state.detailRequest){state.detailLoading=false;renderDetail();}}
  }
  function closeResearch() {state.selected=null;state.detail=null;state.detailRequest++;$('#research-overlay').hidden=true;document.body.style.overflow='';if(state.priorFocus?.isConnected)state.priorFocus.focus();}
  function renderDetailWatch() {
    const button=$('#detail-watch');if(!button)return;const watched=state.watchlist.has(state.selected);button.textContent=t(watched?'removeWatchlist':'addWatchlist');button.setAttribute('aria-pressed',String(watched));button.disabled=state.watchlistSaving;
  }
  function renderDetailJob() {
    const el=$('#detail-job');const job=state.jobs.find(j=>activeJob(j)&&jobSymbol(j)===state.selected);el.hidden=!state.selected||!job;
    if(job)el.innerHTML=`<strong>${esc(jobName(job))}</strong><progress max="1" value="${progressOf(job)}" aria-label="${esc(jobName(job))}"></progress><span>${pct(progressOf(job),0)}</span><span class="detail-job-message">${esc(job.message||t(job.status))}</span>`;
    const analyze=$('#analyze-security');if(analyze)analyze.disabled=!!job&&jobAction(job)==='analyze';
  }
  function detailsEmpty(title='noDataSection',copy='noDataSectionText',action=false) {return `<div class="detail-empty"><h3>${esc(t(title))}</h3><p>${esc(t(copy))}</p>${action?`<button type="button" class="button primary" data-analyze>${esc(t('analyzeSecurity'))}</button>`:''}</div>`;}
  function renderDetail() {
    if(!state.selected)return;const d=state.detail||{symbol:state.selected};const p=d.profile||{};const q=d.quote||{};
    setText('#detail-symbol',state.selected);setText('#research-title',d.name||p.name||state.selected);setText('#detail-exchange',d.exchange||p.exchange||'—');
    setText('#detail-profile-line',[d.sector||p.finnhubIndustry||p.industry,p.country,p.currency].filter(Boolean).join(' · '));
    setText('#detail-price',finite(q.price??q.c)?`${p.currency&&p.currency!=='USD'?p.currency+' ':''}${num(q.price??q.c)}`:'—');
    const change=q.change_pct??q.dp;setText('#detail-change',points(change,2,true));$('#detail-change').className=direction(change);
    setText('#detail-quote-source',[q.source,q.as_of?`${t('asOf')} ${dateText(q.as_of,true)}`:null].filter(Boolean).join(' · '));
    setText('#detail-updated',d.updated_at?`${t('lastUpdated')} ${dateText(d.updated_at,true)}`:'');renderDetailWatch();
    $('#portfolio-handoff').href='/desk.html?symbols='+encodeURIComponent(state.selected);
    $$('.detail-tabs button').forEach(button=>{const active=button.dataset.detailTab===state.detailTab;button.classList.toggle('active',active);active?button.setAttribute('aria-current','page'):button.removeAttribute('aria-current');});
    const body=$('#detail-body');
    if(state.detailError){body.innerHTML=`<div class="inline-error">${esc(t('securityLoadFailed'))} ${esc(state.detailError)}</div><button type="button" class="button secondary" data-retry-detail>${esc(t('retry'))}</button>`;}
    else if(state.detailLoading){body.innerHTML=`<p class="empty-copy">${esc(t('loadingSecurity'))}</p>`;}
    else {
      const views={overview:renderOverview,fundamentals:renderFundamentals,news:renderNews,earnings:renderEarnings,research:renderResearch,sources:renderSources};body.innerHTML=views[state.detailTab](d);
      if(state.detailTab==='overview')drawChart(d);
      if(state.detailTab==='research'){const input=$('#research-question');if(input)input.value=state.question;}
    }
    renderDetailJob();
  }
  function metric(label,value,note='',className='') {return `<div><span class="metric-label">${esc(t(label))}</span><strong class="metric-value ${esc(className)}">${esc(value)}</strong>${note?`<span class="metric-note">${esc(note)}</span>`:''}</div>`;}
  function definitionList(entries,compactList=false) {return `<dl class="metric-list ${compactList?'compact':''}">${entries.map(([label,value])=>`<dt>${esc(t(label))}</dt><dd>${esc(value)}</dd>`).join('')}</dl>`;}
  function technicalValue(key,value) {
    if(['momentum_20','momentum_60','volatility_20','drawdown_252','annual_vol','max_drawdown'].includes(key))return pct(value,2);
    if(key==='average_dollar_volume_20')return finite(value)?'$'+compact(value):'—';
    return scalar(value);
  }
  function riskMarkup(d) {
    const flags=Array.isArray(d.risk?.flags)?d.risk.flags:Array.isArray(d.risk)?d.risk:[];
    return `<section class="detail-section"><div class="section-head"><h3>${esc(t('risk'))}</h3></div>${flags.length?`<ul class="risk-list">${flags.map(flag=>{const raw=typeof flag==='string'?flag:flag.message||flag.description||flag.title||JSON.stringify(flag);const level=typeof flag==='object'?flag.severity||flag.level:'warning';return `<li class="${esc(['critical','high'].includes(level)?'critical':['info','low'].includes(level)?'info':'')}">${esc(state.lang==='zh'?(riskTranslations[raw]||raw):raw)}</li>`;}).join('')}</ul>`:`<p class="empty-copy compact">${esc(t('noRiskFlags'))}</p>`}<p class="risk-foot">${esc(t('riskNote'))}</p></section>`;
  }
  function renderOverview(d) {
    const f=d.forecast||{};const technicals=d.technicals||{};const hasForecast=finite(f.expected_return);const hasDetail=!!d.updated_at||Object.keys(d.profile||{}).length||Object.keys(d.quote||{}).length;
    if(!hasDetail&&!hasForecast&&!Array.isArray(d.history))return detailsEmpty('noSecurityAnalysis','noSecurityAnalysisText',true);
    const metrics=`<div class="metrics-grid">${metric('expectedReturn',pct(f.expected_return,2,true),t('horizonNote'),direction(f.expected_return))}${metric('calibratedRange',finite(f.low_return)&&finite(f.high_return)?`${pct(f.low_return,1)} / ${pct(f.high_return,1)}`:'—',f.session?`${t('forecastSession')} ${f.session}`:'')}${metric('annualVol',pct(technicals.volatility_20??d.annual_vol??d.risk?.annual_vol,1),t('volatility_20'))}${metric('rankIC',num(f.rank_ic,3),t('forecastQuality'))}</div>`;
    const chart=`<section class="chart-box"><div class="chart-toolbar"><h3>${esc(t('history'))}</h3><div class="chart-ranges" aria-label="${esc(t('history'))}">${[[21,'1M'],[63,'3M'],[126,'6M'],[252,'1Y'],[0,state.lang==='zh'?'全部':'All']].map(([n,label])=>`<button type="button" class="${state.chartRange===n?'active':''}" data-chart-range="${n}" aria-pressed="${state.chartRange===n}">${label}</button>`).join('')}</div></div><div class="chart-selected" id="chart-selected" aria-live="polite"></div><div id="price-chart-container"></div><div class="chart-caption"><span>${esc(t('historicalPrices'))}</span><span>${esc(t('chartInstructions'))}</span></div></section>`;
    const diagnosticEntries=[['forecastMae',pct(f.cv_mae)],['rankIC',num(f.rank_ic,3)],['directionAccuracy',pct(f.direction_accuracy,1)],['validationObservations',count(f.validation_observations)],['trainingRows',count(f.training_rows)]];
    if(f.model||f.method)diagnosticEntries.push(['model',f.model||f.method]);
    const technicalKeys=['rsi_14','macd','macd_signal','momentum_20','momentum_60','sma_20','sma_50','sma_200','average_dollar_volume_20','drawdown_252','beta_spy'];
    const techEntries=technicalKeys.filter(k=>finite(technicals[k])).map(k=>[k,technicalValue(k,technicals[k])]);
    const quality=f.quality?`<div class="quality-line"><strong>${esc(t('forecastQuality'))}:</strong>${typeof f.quality==='object'?esc(f.quality.message||f.quality.label||f.quality.status||JSON.stringify(f.quality)):esc(t(f.quality))}</div>`:'';
    return metrics+(!hasForecast?`<p class="empty-copy compact">${esc(t('noForecastEvidence'))} ${esc(t('noForecastEvidenceText'))}</p>`:'')+chart+`<div class="diagnostic-grid"><section><div class="section-head"><h3>${esc(t('diagnostics'))}</h3></div>${definitionList(diagnosticEntries,true)}${quality}</section><section><div class="section-head"><h3>${esc(t('technicals'))}</h3></div>${techEntries.length?definitionList(techEntries,true):`<p class="empty-copy compact">${esc(t('noDataSection'))}</p>`}</section></div>`+riskMarkup(d);
  }
  function chartRows(d) {const raw=Array.isArray(d.history)?d.history:[];const rows=raw.filter(r=>r&&finite(r.close)&&r.date).map(r=>({date:r.date,close:Number(r.close)})).sort((a,b)=>String(a.date).localeCompare(String(b.date)));return state.chartRange?rows.slice(-state.chartRange):rows;}
  function drawChart(d) {
    const container=$('#price-chart-container');if(!container)return;const rows=chartRows(d);
    if(rows.length<2){container.innerHTML=`<p class="empty-copy">${esc(t('noHistory'))}</p>`;setText('#chart-selected','');return;}
    const width=960,height=275,pad={left:58,right:15,top:18,bottom:28};const values=rows.map(r=>r.close);const lo=Math.min(...values),hi=Math.max(...values);const span=Math.max(hi-lo,Math.abs(hi)*.015,1e-6);const min=lo-span*.1,max=hi+span*.1;
    const x=i=>pad.left+i/(rows.length-1)*(width-pad.left-pad.right);const y=v=>pad.top+(max-v)/(max-min)*(height-pad.top-pad.bottom);
    const path=rows.map((r,i)=>`${i?'L':'M'}${x(i).toFixed(2)},${y(r.close).toFixed(2)}`).join(' ');const area=path+` L${x(rows.length-1)},${height-pad.bottom} L${pad.left},${height-pad.bottom} Z`;
    const ticks=[0,.25,.5,.75,1].map(v=>{const py=pad.top+v*(height-pad.top-pad.bottom);const value=max-v*(max-min);return `<path d="M${pad.left},${py}H${width-pad.right}" stroke="#e8eef5"/><text x="${pad.left-9}" y="${py+4}" text-anchor="end" class="axis-text">${esc(num(value,Math.abs(value)<5?2:0))}</text>`;}).join('');
    const dateTicks=[0,Math.floor((rows.length-1)/2),rows.length-1].map((i,k)=>`<text x="${x(i)}" y="${height-5}" text-anchor="${k===0?'start':k===2?'end':'middle'}" class="axis-text">${esc(String(rows[i].date).slice(0,10))}</text>`).join('');
    container.innerHTML=`<svg class="price-chart" viewBox="0 0 ${width} ${height}" tabindex="0" role="img" aria-label="${esc(t('priceChart'))}"><defs><linearGradient id="price-fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4679bd" stop-opacity=".15"/><stop offset="1" stop-color="#4679bd" stop-opacity="0"/></linearGradient></defs>${ticks}<path d="${area}" fill="url(#price-fill)"/><path d="${path}" fill="none" stroke="#3b6faa" stroke-width="2.3" stroke-linejoin="round" stroke-linecap="round"/>${dateTicks}<line id="chart-cursor" y1="${pad.top}" y2="${height-pad.bottom}" stroke="#97aac2" stroke-dasharray="4 4"/><circle id="chart-point" r="4.2" fill="#2d63b8" stroke="white" stroke-width="2"/></svg>`;
    const svg=$('svg',container);let current=state.chartIndex===null?rows.length-1:Math.min(state.chartIndex,rows.length-1);
    const update=index=>{current=Math.max(0,Math.min(rows.length-1,index));state.chartIndex=current;const row=rows[current];const line=$('#chart-cursor',svg),point=$('#chart-point',svg);line.setAttribute('x1',String(x(current)));line.setAttribute('x2',String(x(current)));point.setAttribute('cx',String(x(current)));point.setAttribute('cy',String(y(row.close)));$('#chart-selected').innerHTML=`<span>${esc(dateText(row.date))}</span><strong>${num(row.close)}</strong><span>${esc(d.profile?.currency||'USD')}</span>`;};
    svg.addEventListener('pointermove',event=>{const rect=svg.getBoundingClientRect();const px=(event.clientX-rect.left)/rect.width*width;update(Math.round((px-pad.left)/(width-pad.left-pad.right)*(rows.length-1)));});
    svg.addEventListener('keydown',event=>{if(['ArrowLeft','ArrowRight','Home','End'].includes(event.key)){event.preventDefault();update(event.key==='Home'?0:event.key==='End'?rows.length-1:current+(event.key==='ArrowRight'?1:-1));}});update(current);
  }
  const fundamentalKeys=['marketCapitalization','peTTM','peBasicExclExtraTTM','pbQuarterly','roeTTM','revenueGrowthTTMYoy','netProfitMarginTTM','operatingMarginTTM','grossMarginTTM','dividendYieldIndicatedAnnual','epsTTM','epsBasicExclExtraItemsTTM','revenuePerShareTTM','currentRatioQuarterly','totalDebt_totalEquityQuarterly'];
  function renderFundamentals(d) {
    const p=d.profile||{};let f=d.fundamentals||{};if(f.metric&&typeof f.metric==='object')f=f.metric;
    const entries=fundamentalKeys.filter(k=>finite(f[k]??(k==='marketCapitalization'?p[k]:undefined))).map(k=>[k,scalar(f[k]??p[k])]);
    const profileEntries=[['industry',p.finnhubIndustry||p.industry||d.sector],['country',p.country],['currency',p.currency],['exchange',p.exchange||d.exchange],['ipo',p.ipo]].filter(([,v])=>v);
    const website=safeUrl(p.weburl||p.website);const profile=profileEntries.length||website?`<section class="detail-section"><div class="section-head"><h3>${esc(t('company'))}</h3></div>${definitionList(profileEntries)}${website?`<p class="risk-foot"><a href="${esc(website)}" target="_blank" rel="noopener noreferrer">${esc(t('website'))}</a></p>`:''}${p.description?`<p class="risk-foot">${esc(p.description)}</p>`:''}</section>`:'';
    const metrics=entries.length?`<section class="detail-section"><div class="section-head"><h3>${esc(t('financialMetrics'))}</h3></div><div class="fundamental-grid">${definitionList(entries.slice(0,Math.ceil(entries.length/2)))}${definitionList(entries.slice(Math.ceil(entries.length/2)))}</div><p class="risk-foot">${esc(t('financialNote'))}</p></section>`:detailsEmpty();
    const insiders=Array.isArray(d.insiders)?d.insiders:Array.isArray(d.insiders?.data)?d.insiders.data:[];
    const insiderTable=insiders.length?`<section class="detail-section"><div class="section-head"><h3>${esc(t('insiders'))}</h3></div><div class="table-scroll"><table class="data-table"><thead><tr><th>${esc(t('insiderName'))}</th><th>${esc(t('transactionDate'))}</th><th>${esc(t('transactionCode'))}</th><th class="number">${esc(t('shares'))}</th><th class="number">${esc(t('transactionPrice'))}</th></tr></thead><tbody>${insiders.slice(0,25).map(r=>`<tr><td>${esc(r.name||r.person||'—')}</td><td>${esc(dateText(r.transactionDate||r.filingDate))}</td><td>${esc(r.transactionCode||'—')}</td><td class="number">${count(r.change??r.share)}</td><td class="number">${num(r.transactionPrice??r.price)}</td></tr>`).join('')}</tbody></table></div></section>`:'';
    const known=new Set(fundamentalKeys);const extra=Object.entries(f).filter(([k,v])=>!known.has(k)&&finite(v));
    const extras=extra.length?`<details class="raw-detail"><summary>${esc(t('additionalMetrics'))} (${extra.length})</summary>${definitionList(extra.map(([k,v])=>[k,scalar(v)]),true)}</details>`:'';
    return profile+metrics+insiderTable+extras;
  }
  function renderNews(d) {
    const news=Array.isArray(d.news)?d.news:[];
    if(!news.length)return detailsEmpty('noNews','noDataSectionText');
    return `<section class="detail-section"><div class="section-head"><h3>${esc(t('recentNews'))}</h3><span class="source-inline">${count(news.length)}</span></div><div class="news-list">${news.map(item=>{const url=safeUrl(item.url);return `<article class="news-item"><div class="news-meta"><span>${esc(item.source||t('source'))}</span><time>${esc(dateText(item.datetime||item.published_at,true))}</time></div><h3>${url?`<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(item.headline||item.title||'—')}</a>`:esc(item.headline||item.title||'—')}</h3>${item.summary?`<p>${esc(item.summary)}</p>`:''}${url?`<a class="news-link" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(t('readSource'))}</a>`:''}</article>`;}).join('')}</div></section>`;
  }
  function renderEarnings(d) {
    const earnings=Array.isArray(d.earnings)?d.earnings:[];const recs=Array.isArray(d.recommendations)?d.recommendations:[];const latest=[...recs].sort((a,b)=>String(b.period).localeCompare(String(a.period)))[0];
    const keys=['strongBuy','buy','hold','sell','strongSell'];const total=latest?keys.reduce((sum,k)=>sum+(finite(latest[k])?Number(latest[k]):0),0):0;
    const consensus=latest?`<div class="consensus-summary"><div class="consensus-bars">${keys.map(key=>`<div class="consensus-bar"><span>${esc(t(key))}</span><div class="consensus-track"><i style="width:${total?Number(latest[key]||0)/total*100:0}%"></i></div><strong>${count(latest[key])}</strong></div>`).join('')}</div><div class="consensus-total"><strong>${count(total)}</strong><span>${esc(t('analysts'))}</span><span>${esc(dateText(latest.period))}</span></div></div><p class="consensus-caption">${esc(t('consensusNote'))}</p>`:`<p class="empty-copy compact">${esc(t('noConsensus'))}</p>`;
    return `<section class="detail-section"><div class="section-head"><h3>${esc(t('earningsHistory'))}</h3></div>${earnings.length?`<div class="table-scroll"><table class="data-table"><thead><tr><th>${esc(t('period'))}</th><th class="number">${esc(t('actualEps'))}</th><th class="number">${esc(t('estimatedEps'))}</th><th class="number">${esc(t('surprise'))}</th></tr></thead><tbody>${[...earnings].sort((a,b)=>String(b.period).localeCompare(String(a.period))).map(r=>`<tr><td>${esc(r.period||r.date||'—')}</td><td class="number">${num(r.actual)}</td><td class="number">${num(r.estimate)}</td><td class="number ${direction(r.surprisePercent)}">${points(r.surprisePercent,2,true)}</td></tr>`).join('')}</tbody></table></div>`:`<p class="empty-copy compact">${esc(t('noEarnings'))}</p>`}</section><section class="detail-section"><div class="section-head"><h3>${esc(t('analystConsensus'))}</h3></div>${consensus}</section>`;
  }
  function sourceChips(sources,d) {
    if(!Array.isArray(sources)||!sources.length)return '';
    const all=[...(Array.isArray(d.evidence)?d.evidence:[]),...(Array.isArray(d.research?.sources)?d.research.sources:[])];
    return `<div class="agent-source-list">${sources.map(source=>{const item=typeof source==='string'?(all.find(x=>String(x.id)===source)||{id:source,source}):source||{};const url=safeUrl(item.url);const label=item.id?`[${item.id}] ${item.source||item.title||''}`:item.source||item.title||t('source');return url?`<a class="source-chip" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(label)}</a>`:`<span class="source-chip">${esc(label)}</span>`;}).join('')}</div>`;
  }
  function renderResearch(d) {
    const r=d.research||{};const job=state.jobs.find(j=>activeJob(j)&&jobAction(j)==='research'&&jobSymbol(j)===state.selected);
    const form=`<form class="research-question" id="research-form"><label for="research-question">${esc(t('askResearch'))}</label><textarea id="research-question" name="question" maxlength="2000" placeholder="${esc(t('questionPlaceholder'))}" required></textarea><p>${esc(t('questionHelp'))}</p><div class="research-submit"><span>${esc(t('researchUsesModel'))}</span><button class="button primary" type="submit" ${job?'disabled':''}>${esc(t(job?'researchRunning':'runResearch'))}</button></div></form>`;
    const sections=Array.isArray(r.sections)?r.sections:[];const answer=sections.length?'':typeof r.answer==='string'?r.answer:typeof r.content==='string'?r.content:'';
    if(!answer&&!sections.length)return form+(job?`<p class="empty-copy">${esc(t('researchRunning'))}</p>`:detailsEmpty('researchMissing','researchMissingText'));
    const meta=`<div class="research-meta">${r.status?statusPill(r.status):''}${r.model?`<span>${esc(t('generatedBy'))}: <strong>${esc(r.model)}</strong></span>`:''}${r.created_at?`<time>${esc(dateText(r.created_at,true))}</time>`:''}</div>`;
    return form+meta+(answer?`<section class="detail-section"><div class="section-head"><h3>${esc(t('synthesis'))}</h3></div><div class="research-answer">${esc(answer)}</div>${sourceChips(r.sources,d)}</section>`:'')+sections.map(section=>`<section class="agent-report"><div class="agent-report-head"><h3>${esc(t(({equity:'equityResearch',news:'news',quant:'quantResearch',market:'marketContext',risk:'risk'})[section.role]||section.role||section.title||'research'))}</h3>${section.status?statusPill(section.status):''}</div><div class="research-answer">${esc(section.content||section.answer||'')}</div>${sourceChips(section.sources,d)}</section>`).join('');
  }
  function renderSources(d) {
    const coverage=d.coverage&&typeof d.coverage==='object'?d.coverage:{};const c=Object.entries(coverage).filter(([,v])=>v!==null&&v!==undefined);
    const sources=[...(Array.isArray(d.evidence)?d.evidence:[]),...(Array.isArray(d.research?.sources)?d.research.sources.filter(x=>x&&typeof x==='object'):[])];
    const seen=new Set();const unique=sources.filter(x=>{const id=x.id||x.url||JSON.stringify(x);if(seen.has(id))return false;seen.add(id);return true;});
    return (c.length?`<section class="detail-section"><div class="section-head"><h3>${esc(t('coverageDetails'))}</h3></div><div class="coverage-detail">${c.map(([k,v])=>`<div><span>${esc(t(k))}</span>${statusPill(v)}</div>`).join('')}</div></section>`:'')+`<section class="detail-section"><div class="section-head"><h3>${esc(t('evidenceSources'))}</h3></div>${unique.length?`<div class="source-list">${unique.map(source=>{const url=safeUrl(source.url);return `<article class="source-item"><strong>${esc(source.id?`[${source.id}] `:'')}${esc(source.source||source.title||source.kind||t('source'))}</strong><span>${esc(dateText(source.as_of||source.fetched_at||source.datetime,true))}</span>${source.kind?`<span>${esc(t(source.kind))}</span>`:''}${url?`<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(url)}</a>`:''}</article>`;}).join('')}</div>`:`<p class="empty-copy compact">${esc(t('noSources'))}</p>`}</section><details class="raw-detail"><summary>${esc(t('rawEvidence'))}</summary><pre>${esc(JSON.stringify(d,null,2))}</pre></details>`;
  }
  function exportDetail() {
    if(!state.detail||!state.detail.updated_at){toast(t('nothingToExport'),true);return;}
    const blob=new Blob([JSON.stringify(state.detail,null,2)],{type:'application/json'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=`finopd-${String(state.selected).replace(/[^a-zA-Z0-9.-]/g,'_')}-${new Date().toISOString().slice(0,10)}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);toast(t('exported'));
  }
  function bind() {
    $('#language-toggle').addEventListener('click',()=>{state.lang=state.lang==='zh'?'en':'zh';storage.set('finopd.language',state.lang);translate();});
    $('#filter-form').addEventListener('submit',event=>{event.preventDefault();loadUniverse({reset:true});});
    let timer;$('#symbol-search').addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(()=>loadUniverse({reset:true}),300);});
    ['#security-kind','#exchange-filter','#sort-order'].forEach(selector=>$(selector).addEventListener('change',()=>loadUniverse({reset:true})));
    $('#previous-page').addEventListener('click',()=>{state.offset=Math.max(0,state.offset-state.limit);loadUniverse();});$('#next-page').addEventListener('click',()=>{state.offset+=state.limit;loadUniverse();});
    $('#refresh-market').addEventListener('click',()=>{loadStatus();loadUniverse();});$('#retry-connection').addEventListener('click',()=>refreshAll());
    $('#sync-directory').addEventListener('click',event=>submitJob({action:'sync'},event.currentTarget));$('#scan-market').addEventListener('click',event=>submitJob({action:'scan',scope:'all'},event.currentTarget));
    $('#scan-watchlist').addEventListener('click',event=>{if(!state.watchlist.size)return toast(t('emptyWatchlistScan'),true);submitJob({action:'scan',scope:'watchlist'},event.currentTarget);});
    $('#refresh-jobs').addEventListener('click',()=>loadJobs());$('#detail-watch').addEventListener('click',()=>toggleWatch(state.selected));
    $('#analyze-security').addEventListener('click',event=>submitJob({action:'analyze',symbol:state.selected,deep:false,language:state.lang},event.currentTarget));$('#export-security').addEventListener('click',exportDetail);
    document.addEventListener('click',event=>{
      const node=event.target.closest('button,a,[data-close-research]');if(!node)return;
      if(node.dataset.view){event.preventDefault();showView(node.dataset.view);}
      else if(node.hasAttribute('data-watch'))toggleWatch(node.dataset.watch);
      else if(node.hasAttribute('data-security'))openSecurity(node.dataset.security);
      else if(node.hasAttribute('data-cancel-job'))cancelJob(node.dataset.cancelJob,node);
      else if(node.hasAttribute('data-close-research'))closeResearch();
      else if(node.hasAttribute('data-detail-tab')){state.detailTab=node.dataset.detailTab;renderDetail();$('#detail-body').scrollTop=0;}
      else if(node.hasAttribute('data-chart-range')){state.chartRange=Number(node.dataset.chartRange);state.chartIndex=null;renderDetail();}
      else if(node.hasAttribute('data-retry-list'))loadUniverse();
      else if(node.hasAttribute('data-sync'))submitJob({action:'sync'},node);
      else if(node.hasAttribute('data-retry-detail'))loadDetail(state.selected);
      else if(node.hasAttribute('data-analyze'))submitJob({action:'analyze',symbol:state.selected,deep:false,language:state.lang},node);
    });
    document.addEventListener('input',event=>{if(event.target.id==='research-question')state.question=event.target.value;});
    document.addEventListener('submit',event=>{if(event.target.id!=='research-form')return;event.preventDefault();const question=state.question.trim();if(!question)return toast(t('researchQuestionRequired'),true);submitJob({action:'research',symbol:state.selected,question,language:state.lang},$('button[type=submit]',event.target));});
    document.addEventListener('keydown',event=>{
      if(!state.selected)return;
      if(event.key==='Escape'){event.preventDefault();closeResearch();}
      if(event.key==='Tab'){
        const sheet=$('.research-sheet');const focusable=$$('a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex="0"]',sheet).filter(el=>el.getClientRects().length);
        const first=focusable[0],last=focusable.at(-1);if(event.shiftKey&&(document.activeElement===first||document.activeElement===sheet)){event.preventDefault();last?.focus();}else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first?.focus();}
      }
    });
    window.addEventListener('hashchange',()=>{const view=location.hash.slice(1);if(['market','watchlist','jobs'].includes(view))showView(view);});
    window.addEventListener('storage',event=>{if(event.key==='finopd.language'){state.lang=event.newValue==='zh'?'zh':'en';translate();}});
  }
  async function refreshAll() {await Promise.allSettled([loadStatus(),loadUniverse(),loadWatchlist(),loadJobs()]);}
  async function tick() {
    if(state.tickBusy||document.hidden)return;state.tickBusy=true;
    try {
      await loadStatus({silent:true});await loadJobs({silent:true});
      if(state.jobs.some(activeJob)&&Date.now()-state.lastMarketRefresh>25000)loadUniverse({silent:true});
    } finally {state.tickBusy=false;}
  }
  bind();translate();const initial=location.hash.slice(1);if(['market','watchlist','jobs'].includes(initial))showView(initial);refreshAll();setInterval(tick,10000);
  const linkedSymbol=new URLSearchParams(location.search).get('symbol');
  if(linkedSymbol&&/^[A-Z0-9][A-Z0-9.\-^/$]{0,24}$/i.test(linkedSymbol))openSecurity(linkedSymbol.toUpperCase());
})();
