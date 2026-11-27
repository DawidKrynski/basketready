Class BasketReady.Process.HumidityAnalysis Extends Ens.BusinessProcessBPL [ ClassType = persistent ]
{
XData BPL [ XMLNamespace = "http://www.intersystems.com/bpl" ]
{
<process language="objectscript" request="SC.Core.BP.Message.IssueAnalysisRequest" response="Ens.Response" contextsuperclass="SC.Core.BP.IssueContext" height="2500" width="2000">
<context><property name="lastAction" type="%String" instantiate="0" /></context>
<sequence xend="200" yend="1800">
<assign name="issueId" property="context.issueId" value="request.issueId" action="set" />
<code name="Analyze humidity"><![CDATA[
 Set context.analysis=##class(SC.Core.Data.Internal.IssueAnalysis).%OpenId(request.issueAnalysisId)
 Set context.analysis.processName=request.targetProcess
 Set detail=##class(%DynamicObject).%FromJSON(##class(BasketReady.Process.HumidityAnalysis).Details(request.issueId))
 Set context.analysis.severity=detail.severity,context.analysis.urgency=detail.urgency
 Set context.analysis.rootCauseAnalysis=detail.rootCause,context.analysis.impactAnalysis=detail.impact
 Do context.createNewScenario()
 Set s=context.newScenario,s.optionNumber="A",s.optionName="Move sensitive lots to the dry zone and inspect"
 Set s.description=detail.rate_". Arrange physical handling and inspect indoor humidity.",s.costImpact=detail.cost,s.recommended=1,s.feasibility=1
 Do context.addScenarioToAnalysis()
 Do context.createNewScenario()
 Set s=context.newScenario,s.optionNumber="B",s.optionName="Monitor only",s.description="Continue humidity monitoring without moving stock.",s.costImpact=0,s.feasibility=1
 Do context.addScenarioToAnalysis()
 Set sc=context.saveWorkflowAnalysisToIssue()
 If $System.Status.IsError(sc) Throw ##class(%Exception.StatusException).CreateFromStatus(sc)
]]></code>
<call name="AskSam" target="BasketReady Sam" async="1">
<request type="EnsLib.Workflow.TaskRequest">
<assign property="callrequest.%Actions" value="&quot;A,B&quot;" action="set" />
<assign property="callrequest.%Subject" value="&quot;Humidity alert &quot;_request.issueId" action="set" />
<assign property="callrequest.%Message" value="&quot;Choose dry-zone handling and inspection (A) or monitoring (B).&quot;" action="set" />
</request>
<response type="EnsLib.Workflow.TaskResponse"><assign property="context.lastAction" value="callresponse.%Action" action="set" /></response>
</call>
<sync name="Wait for Sam" calls="AskSam" type="all" />
<code name="Record decision"><![CDATA[
 // The workflow records the handling decision; warehouse staff carry it out.
 Do ##class(SC.Core.Util.IssueUtil).WorkflowActionStatus(request.issueId,1)
]]></code>
</sequence>
</process>
}
ClassMethod Details(issueId As %String) As %String [ Language = python ]
{
    import iris, sys
    app_path = str(iris.gref("^BasketReady")["appDir"]) + "/src/python"
    if app_path not in sys.path:
        sys.path.insert(0, app_path)
    import json
    from basketready.runtime import analysis
    return json.dumps(analysis(issueId))
}
Storage Default { <Type>%Storage.Persistent</Type> }
}
