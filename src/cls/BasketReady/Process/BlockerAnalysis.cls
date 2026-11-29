Class BasketReady.Process.BlockerAnalysis Extends Ens.BusinessProcessBPL [ ClassType = persistent ]
{
XData BPL [ XMLNamespace = "http://www.intersystems.com/bpl" ]
{
<process language="objectscript" request="SC.Core.BP.Message.IssueAnalysisRequest" response="Ens.Response" contextsuperclass="SC.Core.BP.IssueContext" height="2500" width="2000">
<context><property name="lastAction" type="%String" instantiate="0" /></context>
<sequence xend="200" yend="1800">
<assign name="issueId" property="context.issueId" value="request.issueId" action="set" />
<code name="Analyze shared component"><![CDATA[
 Set context.analysis=##class(SC.Core.Data.Internal.IssueAnalysis).%OpenId(request.issueAnalysisId)
 Set context.analysis.processName=request.targetProcess
 Set detail=##class(%DynamicObject).%FromJSON(##class(BasketReady.Pack.Bridge).Details(request.issueId))
 Set context.analysis.severity=2,context.analysis.urgency=2
 Set context.analysis.rootCauseAnalysis=detail.rootCause,context.analysis.impactAnalysis=detail.impact
 For i=0:1:detail.options.%Size()-1 {
   Set option=detail.options.%Get(i)
   Do context.createNewScenario()
   Set s=context.newScenario,s.optionNumber=option.option,s.optionName=option.name
   Set s.description=option.description,s.costImpact=option.costImpact,s.recommended=option.recommended,s.feasibility=1
   Set supporting={"savedValue":0,"savedBaskets":0}
   Set supporting.savedValue=option.savedValue,supporting.savedBaskets=option.savedBaskets
   Set s.supportingData=supporting.%ToJSON()
   Do context.addScenarioToAnalysis()
 }
 Set sc=context.saveWorkflowAnalysisToIssue()
 If $System.Status.IsError(sc) Throw ##class(%Exception.StatusException).CreateFromStatus(sc)
]]></code>
<call name="AskSam" target="BasketReady Sam" async="1">
<request type="EnsLib.Workflow.TaskRequest">
<assign property="callrequest.%Actions" value="&quot;A,B,C&quot;" action="set" />
<assign property="callrequest.%Subject" value="&quot;Packing blocker &quot;_request.issueId" action="set" />
<assign property="callrequest.%Message" value="&quot;Review recovery, cost and warehouse action before selecting.&quot;" action="set" />
</request>
<response type="EnsLib.Workflow.TaskResponse"><assign property="context.lastAction" value="callresponse.%Action" action="set" /></response>
</call>
<sync name="Wait for Sam" calls="AskSam" type="all" />
<code name="Apply decision transaction"><![CDATA[
 Set sc=##class(BasketReady.Pack.Bridge).Apply(request.issueId,context.lastAction)
 If $System.Status.IsError(sc) Throw ##class(%Exception.StatusException).CreateFromStatus(sc)
]]></code>
</sequence>
</process>
}
Storage Default { <Type>%Storage.Persistent</Type> }
}
