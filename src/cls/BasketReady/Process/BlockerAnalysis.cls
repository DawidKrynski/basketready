Class BasketReady.Process.BlockerAnalysis Extends Ens.BusinessProcessBPL [ ClassType = persistent ]
{
XData BPL [ XMLNamespace = "http://www.intersystems.com/bpl" ]
{
<process language="objectscript" request="SC.Core.BP.Message.IssueAnalysisRequest" response="Ens.Response" contextsuperclass="SC.Core.BP.IssueContext" height="2500" width="2000">
<context><property name="actions" type="%String" instantiate="0" /><property name="lastAction" type="%String" instantiate="0" /></context>
<sequence xend="200" yend="1800">
<assign name="issueId" property="context.issueId" value="request.issueId" action="set" />
<code name="Analyze shared component"><![CDATA[
 Set context.analysis=##class(SC.Core.Data.Internal.IssueAnalysis).%OpenId(request.issueAnalysisId)
 Set context.analysis.processName=request.targetProcess
 Set detail=##class(%DynamicObject).%FromJSON(##class(BasketReady.Pack.Bridge).Details(request.issueId))
 Set context.actions=""
 Set context.analysis.severity=2,context.analysis.urgency=2
 Set context.analysis.recommendation=detail.why
 Set context.analysis.rootCauseAnalysis=detail.rootCause,context.analysis.impactAnalysis=detail.impact
 For i=0:1:detail.options.%Size()-1 {
   Set option=detail.options.%Get(i)
   Set context.actions=context.actions_$select(i>0:",",1:"")_option.option
   Do context.createNewScenario()
   Set s=context.newScenario,s.optionNumber=option.option,s.optionName=option.name
   Set s.description=option.description,s.costImpact=option.costImpact,s.recommended=option.recommended,s.feasibility=1
   Set supporting={"savedValue":0,"savedBaskets":0}
   Set supporting.savedValue=option.savedValue,supporting.savedBaskets=option.savedBaskets
   For field="netValue","cashSaved","cashDeferred","futureWasteAvoided","movedUnits","recoveredUnits" {
     If option.%IsDefined(field) { Do supporting.%Set(field,option.%Get(field)) }
   }
   Set s.supportingData=supporting.%ToJSON()
   Do context.addScenarioToAnalysis()
 }
 Set sc=context.saveWorkflowAnalysisToIssue()
 If $System.Status.IsError(sc) Throw ##class(%Exception.StatusException).CreateFromStatus(sc)
]]></code>
<call name="AskSam" target="BasketReady Sam" async="1">
<request type="EnsLib.Workflow.TaskRequest">
<assign property="callrequest.%Actions" value="context.actions" action="set" />
<assign property="callrequest.%Subject" value="&quot;Warehouse decision &quot;_request.issueId" action="set" />
<assign property="callrequest.%Message" value="&quot;Review recovery, cost and warehouse action before selecting.&quot;" action="set" />
</request>
<response type="EnsLib.Workflow.TaskResponse"><assign property="context.lastAction" value="callresponse.%Action" action="set" /></response>
</call>
<sync name="Wait for Sam" calls="AskSam" type="all" />
<code name="Apply decision transaction"><![CDATA[
 Set sc=##class(BasketReady.Pack.Bridge).Apply(request.issueId,context.lastAction,request.issueAnalysisId)
 If $System.Status.IsError(sc) Throw ##class(%Exception.StatusException).CreateFromStatus(sc)
]]></code>
</sequence>
</process>
}
Storage Default { <Type>%Storage.Persistent</Type> }
}
