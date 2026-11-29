Class BasketReady.Install.System Extends %RegisteredObject
{
ClassMethod Run() As %Status
{
    set sc=..CoordinateTasks()
    if $system.Status.IsError(sc) { quit sc }
    do ..TrustBundle()
    new $namespace
    set $namespace="%SYS"
    for user="SuperUser","_SYSTEM" {
        kill p
        set p("ChangePassword")=0
        set sc=##class(Security.Users).Modify(user,.p)
        if $system.Status.IsError(sc) { quit }
    }
    if $system.Status.IsError(sc) { quit sc }
    set resource=..Resource()
    kill p
    set p("Resource")=resource
    set p("NameSpace")="SC",p("DispatchClass")="BasketReady.API.REST",p("AutheEnabled")=32,p("Enabled")=1,p("Recurse")=1
    if ##class(Security.Applications).Exists("/api/basketready") {
        set sc=##class(Security.Applications).Modify("/api/basketready",.p)
    } else {
        set sc=##class(Security.Applications).Create("/api/basketready",.p)
    }
    if $system.Status.IsError(sc) { quit sc }
    kill p
    set p("Resource")=resource
    set p("NameSpace")="SC",p("Path")="/usr/irissys/csp/sc",p("AutheEnabled")=32,p("Enabled")=1,p("CSPZENEnabled")=1,p("DeepSeeEnabled")=1
    if ##class(Security.Applications).Exists("/csp/basketready") {
        set sc=##class(Security.Applications).Modify("/csp/basketready",.p)
    } else {
        set sc=##class(Security.Applications).Create("/csp/basketready",.p)
    }
    if $system.Status.IsError(sc) { quit sc }
    kill p
    set p("NameSpace")="SC",p("Resource")=resource,p("AutheEnabled")=32,p("Enabled")=1,p("ServeFiles")=3
    if ##class(Security.Applications).Exists("/basketready") {
        set sc=##class(Security.Applications).Modify("/basketready",.p)
    } else {
        set sc=##class(Security.Applications).Create("/basketready",.p)
    }
    if $system.Status.IsError(sc) { quit sc }
    kill p
    set p("Enabled")=1,p("Type")=0,p("VerifyPeer")=2,p("CAFile")="/tmp/basketready-ca.pem"
    if ##class(Security.SSLConfigs).Exists("BasketReadyHTTPS") {
        set sc=##class(Security.SSLConfigs).Modify("BasketReadyHTTPS",.p)
    } else {
        set sc=##class(Security.SSLConfigs).Create("BasketReadyHTTPS",.p)
    }
    quit sc
}
/// Required application resource, also called by the static UI installer.
ClassMethod Resource() As %String
{
    new $namespace
    set $namespace="%SYS"
    if '##class(Security.Resources).Exists("BasketReady") {
        set sc=##class(Security.Resources).Create("BasketReady","Use BasketReady warehouse application","")
        if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
    }
    if '##class(Security.Roles).Exists("BasketReady") {
        set sc=##class(Security.Roles).Create("BasketReady","Warehouse operator","BasketReady:U,%DB_SC:RW,%DB_IRISTEMP:RW,%DB_IRISLOCALDATA:R,%DeepSee_Portal:U,%DeepSee_Analyzer:U,%DeepSee_ListingGroup:U,SC_Data_API:R,SC_BI_API:RWU")
        if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
    }
    set roles="BasketReady",sc=##class(Security.Users).AddRoles("SuperUser",.roles)
    if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
    if '##class(Security.Users).Exists("sam") {
        kill p
        set p("Roles")="BasketReady",p("Password")="BasketReadyDemo1!",p("FullName")="Sam - warehouse manager",p("NameSpace")="SC",p("Enabled")=1,p("ChangePassword")=0
        set sc=##class(Security.Users).Create("sam",.p)
        if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
    }
    // Grant dictionary/KPI SELECT only while using the native SCO REST apps.
    for app="/api/SC/scdata/v1","/api/SC/scbi/v1" {
        kill p
        set sc=##class(Security.Applications).Get(app,.p)
        if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
        set match="BasketReady:"_$select(app["scdata":"SC_SC_Dictionary_Select",1:"SC_SC_KPI_Select")
        if p("MatchRoles")'[match { set p("MatchRoles")=p("MatchRoles")_","_match }
        set sc=##class(Security.Applications).Modify(app,.p)
        if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
    }
    quit "BasketReady"
}
/// This dedicated demo replaces both uncoordinated SCO schedulers with our owner.
ClassMethod CoordinateTasks() As %Status
{
    new $namespace
    set $namespace="%SYS"
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT ID FROM %SYS.Task WHERE NameSpace='SC' AND Name IN ('SC_MasterTask','SC_SCDailyTask')")
    while rs.%Next() {
        set id=rs.%Get("ID"),sc=##class(%SYS.Task).Suspend(id,1)
        if $system.Status.IsError(sc) { quit }
        for attempt=1:1:60 {
            set task=##class(%SYS.Task).%OpenId(id)
            set running=task.RunningJobNumber
            kill task
            if 'running { quit }
            hang 1
        }
        if running { set sc=$system.Status.Error(5001,"SCO scheduler did not drain before setup") quit }
    }
    quit $get(sc,1)
}
ClassMethod Grants() As %Status
{
    for statement="GRANT SELECT ON SCHEMA SC_Data TO BasketReady","GRANT SELECT ON SC_Core_Data_Internal.IssueAnalysis TO BasketReady","GRANT SELECT,INSERT,UPDATE,DELETE ON SCHEMA BasketReady_Data TO BasketReady","GRANT SELECT,INSERT,UPDATE,DELETE ON SCHEMA BasketReady_Weather TO BasketReady" {
        set rs=##class(%SQL.Statement).%ExecDirect(,statement)
        if rs.%SQLCODE<0 { quit }
    }
    if rs.%SQLCODE<0 { quit $system.Status.Error(5001,rs.%Message) }
    quit 1
}
ClassMethod TrustBundle() [ Language = python ]
{
    import ssl
    import tempfile
    import time
    from pathlib import Path
    # A dedicated bundle avoids IRIS alerts for expired roots in the OS bundle.
    # Keep verification enabled and retain only roots valid for at least 31 days.
    context = ssl.create_default_context()
    trusted = []
    with tempfile.NamedTemporaryFile(mode="w+", suffix=".pem") as cert_file:
        for der in context.get_ca_certs(binary_form=True):
            pem = ssl.DER_cert_to_PEM_cert(der)
            cert_file.seek(0)
            cert_file.write(pem)
            cert_file.truncate()
            cert_file.flush()
            certificate = ssl._ssl._test_decode_cert(cert_file.name)
            if ssl.cert_time_to_seconds(certificate["notAfter"]) > time.time() + 31 * 86400:
                trusted.append(pem)
    if not trusted:
        raise RuntimeError("No valid trusted CA certificates")
    Path("/tmp/basketready-ca.pem").write_text("".join(trusted))
}
ClassMethod Tasks() As %Status
{
    new $namespace
    set $namespace="%SYS"
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT ID FROM %SYS.Task WHERE Name='BasketReady Refresh'")
    if rs.%Next() { set t=##class(%SYS.Task).%OpenId(rs.%Get("ID")) } else { set t=##class(%SYS.Task).%New() }
    set t.Name="BasketReady Refresh",t.NameSpace="SC",t.TaskClass="BasketReady.Task.Refresh",t.RunAsUser="_SYSTEM"
    set t.DailyFrequency=1,t.DailyFrequencyTime=0,t.DailyIncrement=1,t.TimePeriod=0,t.StartDate=+$h
    quit t.%Save()
}
}
