Class BasketReady.Install.Production Extends %RegisteredObject
{
ClassMethod Run() As %Status
{
    set role=##class(EnsLib.Workflow.RoleDefinition).%OpenId("BasketReady Sam")
    if '$isobject(role) { set role=##class(EnsLib.Workflow.RoleDefinition).%New(),role.Name="BasketReady Sam" }
    set sc=role.%Save()
    if $system.Status.IsError(sc) { quit sc }
    for username="SuperUser","sam" {
    set user=##class(EnsLib.Workflow.UserDefinition).%OpenId(username)
    if '$isobject(user) { set user=##class(EnsLib.Workflow.UserDefinition).%New(),user.Name=username }
    set user.FullName="Sam",user.IsActive=1
    set sc=user.%Save()
    if $system.Status.IsError(sc) { quit sc }
    set membership=##class(EnsLib.Workflow.RoleMembership).%OpenId(role.%Id()_"||"_user.%Id())
    if '$isobject(membership) { set membership=##class(EnsLib.Workflow.RoleMembership).%New() }
    set membership.Role=role,membership.User=user,membership.Ranking=1,membership.Title="Warehouse manager"
    set sc=membership.%Save()
    if $system.Status.IsError(sc) { quit sc }
    }
    set production=##class(Ens.Config.Production).%OpenId("SC.Core.BP.SCDefaultProduction")
    for name="BasketReady Sam","BasketReady.Process.BlockerAnalysis","BasketReady.Process.HumidityAnalysis","BasketReady.Weather.Process","BasketReady.Weather.Service" {
        set item=""
        for i=1:1:production.Items.Count() {
            if production.Items.GetAt(i).Name=name { set item=production.Items.GetAt(i) quit }
        }
        if '$isobject(item) {
            set item=##class(Ens.Config.Item).%New(),item.Name=name
            set item.ClassName=$select(name="BasketReady Sam":"EnsLib.Workflow.Operation",1:name),item.PoolSize=1,item.Enabled=1
            if name="BasketReady.Weather.Service" {
                set setting=##class(Ens.Config.Setting).%New()
                set setting.Target="Adapter",setting.Name="CallInterval",setting.Value="3600"
                do item.Settings.Insert(setting)
            }
            do production.Items.Insert(item)
        }
    }
    set sc=production.%Save()
    if $system.Status.IsError(sc) { quit sc }
    quit ##class(Ens.Director).UpdateProduction(60)
}
}
