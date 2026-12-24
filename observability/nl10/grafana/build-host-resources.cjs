const fs = require('fs');
const path = require('path');
const ds = {type: 'prometheus', uid: 'prometheus'};
let id = 0;
function target(expr, instant = true, legendFormat = '{{host}} · {{role}}') {
  return {refId: 'A', expr, instant, range: !instant, legendFormat, datasource: ds};
}
function panel(type, title, expr, x, y, w, h, unit = 'percentunit', description = '') {
  return {id: ++id, type, title, description, gridPos: {x,y,w,h}, datasource: ds,
    targets: [target(expr, type !== 'timeseries')],
    fieldConfig: {defaults: {unit, displayName: type==='bargauge'?'${__field.labels.host} · ${__field.labels.role}':undefined, min: unit === 'percentunit' ? 0 : undefined,
      max: unit === 'percentunit' ? 1 : undefined, decimals: unit==='short'?0:1,
      color: {mode: type==='bargauge' && unit==='percentunit' ? 'thresholds' : 'palette-classic'}, thresholds: {mode:'absolute',steps:[{color:'green',value:null},{color:'orange',value:0.8},{color:'red',value:0.9}]}}, overrides: []},
    options: type === 'bargauge' ? {orientation:'horizontal',sizing:'manual',minVizHeight:20,maxVizHeight:40,displayMode:'basic',showUnfilled:true,reduceOptions:{calcs:['lastNotNull'],fields:'',values:false}} :
      type === 'timeseries' ? {legend:{displayMode:'table',placement:'bottom',calcs:['mean','lastNotNull']},tooltip:{mode:'multi',sort:'desc'}} : {showHeader:true}};
}
const panels = [];
panels.push({id:++id,type:'text',title:'How to read this dashboard',gridPos:{x:0,y:0,w:24,h:5},
  options:{mode:'markdown',content:'Each repeated group contains one physical server and its current/historical guests. **Physical** CPU/RAM already include virtualization overhead and guest activity; never add physical and guest values. Guest RAM uses MemAvailable (cache is reclaimable); PVE allocated/balloon figures differ. CPU is busy logical-core fraction from a 5-minute rate, then averaged over available 30-second observations in the selected time range; each system has its own CPU denominator.\n\nFilesystem fullness is **1 − available / capacity**, weighted by filesystem capacity *within each system* and then time-averaged. Reserved space counts as unavailable. Local ext/xfs/btrfs/zfs only; duplicate bind mounts are reduced by device. Guest filesystems, hypervisor root filesystems, and backing pools are separate views and must never be summed. NFS/TrueNAS remote data is excluded from guest totals. Backing-pool figures include shared NFS and are shown per source without cross-host aggregation.\n\nPlacement refreshes every 30 seconds from each independent PVE endpoint. Recording rules attach placement at observation time, so history stays with the correct parent. Failed/ambiguous/stale (>90s) placement is withheld. Missing data is **unknown**, never zero. Gaps are omitted from averages; no pre-deployment history exists. Appliances and LXC are inventoried but have no guest OS metrics in this rollout.'}});
panels.push(panel('stat','Fresh Alloy collectors','count(northlake:collector_up == 1)',0,5,6,3,'short'));
panels.push(panel('stat','Placement sources healthy','sum(northlake:pve_source_success)',6,5,6,3,'short'));
panels.push(panel('stat','Ambiguous running guest names','count(count by(host)(northlake:pve_guest_info) > 1) or vector(0)',12,5,6,3,'short'));
panels.push(panel('stat','Stale / missing enrolled collectors','count(northlake_expected_collector unless on(host)(northlake:collector_up == 1)) or vector(0)',18,5,6,3,'short'));
const inventoryTransforms = [{id:'organize',options:{excludeByName:{Time:true,__name__:true,Value:true},indexByName:{host:0,hypervisor:1,vmid:2,state:3,guest_type:4,role:5,site:6},renameByName:{host:'System',hypervisor:'Parent',vmid:'VMID',state:'Power',guest_type:'Type',role:'Role',site:'Site'}}}];
panels.push({...panel('table','Collection gaps (empty means all enrolled systems are reporting)','northlake_expected_collector unless on(host)(northlake:collector_up == 1)',0,8,8,5,'short'),targets:[{...target('northlake_expected_collector unless on(host)(northlake:collector_up == 1)'),format:'table'}],transformations:inventoryTransforms});
panels.push({...panel('table','Guest inventory (includes appliances, LXC and stopped guests)','northlake:guest_inventory',8,8,16,5,'short'),targets:[{...target('northlake:guest_inventory'),format:'table'}],transformations:inventoryTransforms});
panels.push({id:++id,type:'row',title:'$hypervisor · physical/cloud system and guests',repeat:'hypervisor',repeatDirection:'v',collapsed:false,gridPos:{x:0,y:13,w:24,h:1},panels:[]});
const filter = '{hypervisor=~"$hypervisor",site=~"$site"}';
panels.push(panel('bargauge','CPU busy · selected-range average','avg_over_time(northlake:cpu_busy:ratio_by_placement'+filter+'[$__range])',0,14,8,7));
panels.push(panel('bargauge','RAM used · selected-range average','avg_over_time(northlake:memory_used:ratio_by_placement'+filter+'[$__range])',8,14,8,7));
panels.push(panel('bargauge','Local FS unavailable · selected-range average','avg_over_time(northlake:filesystem_unavailable:ratio_by_placement'+filter+'[$__range])',16,14,8,7));
panels.push(panel('timeseries','CPU busy · 5-minute rate','northlake:cpu_busy:ratio_by_placement'+filter,0,21,12,8));
panels.push(panel('timeseries','RAM used · instantaneous','northlake:memory_used:ratio_by_placement'+filter,12,21,12,8));
panels.push(panel('timeseries','Local FS unavailable · capacity-weighted per system','northlake:filesystem_unavailable:ratio_by_placement'+filter,0,29,12,8));
panels.push(panel('bargauge','Local filesystem capacity · current','northlake:filesystem_capacity:bytes * on(host,role,site) group_left(hypervisor) northlake:node_info'+filter,12,29,12,8,'bytes'));
const pools='northlake_pve_storage_';
const poolfilter='{job="northlake-unix",hypervisor=~"$hypervisor",site=~"$site"}';
const poolvalue = name => 'max by(hypervisor,storage,storage_type,shared) ('+pools+name+poolfilter+')';
panels.push({...panel('table','Backing pools · current (separate from guest filesystems)',pools+'used_bytes'+poolfilter,0,37,24,7,'bytes',
  'PVE API storage accounting: LVM-thin is allocated physical data; LVM is allocated logical extents; dir/NFS report filesystem usage. The local dir aliases the host root filesystem. Shared NFS appears once per reporting PVE endpoint and is never summed. These are not additive across storage IDs or with guest filesystem totals.'),
  targets:[{...target(poolvalue('used_bytes')),format:'table',refId:'A'},
    {...target(poolvalue('capacity_bytes')),format:'table',refId:'B'},
    {...target('('+poolvalue('used_bytes')+' / '+poolvalue('capacity_bytes')+') and ('+poolvalue('active')+' == 1)'),format:'table',refId:'C'},
    {...target(poolvalue('active')),format:'table',refId:'D'}],
  transformations:[{id:'merge',options:{}},{id:'filterFieldsByName',options:{include:{names:['hypervisor','storage','storage_type','shared','Value #A','Value #B','Value #C','Value #D']}}}],
  fieldConfig:{defaults:{unit:'bytes'},overrides:[{matcher:{id:'byName',options:'Value #C'},properties:[{id:'unit',value:'percentunit'},{id:'displayName',value:'Usage'}]},{matcher:{id:'byName',options:'Value #A'},properties:[{id:'displayName',value:'Used'}]},{matcher:{id:'byName',options:'Value #B'},properties:[{id:'displayName',value:'Capacity'}]},{matcher:{id:'byName',options:'Value #D'},properties:[{id:'unit',value:'none'},{id:'displayName',value:'State'},{id:'mappings',value:[{type:'value',options:{'0':{text:'Inactive'},'1':{text:'Active'}}}]}]}]}});
const dashboard = {uid:'northlake-host-resources',title:'Northlake · Host & VM Resources',schemaVersion:41,version:1,
  tags:['northlake','prometheus','infrastructure'],timezone:'browser',refresh:'30s',time:{from:'now-1h',to:'now'},
  graphTooltip:1,editable:false,panels,
  templating:{list:[{name:'site',label:'Site',type:'query',datasource:ds,query:'label_values(northlake:node_info,site)',refresh:1,multi:true,includeAll:true,allValue:'.*',current:{text:'All',value:'$__all'}},
    {name:'hypervisor',label:'Physical / cloud host',type:'query',datasource:ds,query:'label_values(northlake:node_info{site=~"$site"},hypervisor)',refresh:2,sort:1,multi:true,includeAll:true,allValue:'.*',current:{text:'All',value:'$__all'}}]}};
fs.writeFileSync(path.join(__dirname,'host-resources.json'),JSON.stringify(dashboard,null,2)+'\n');
console.log('Dashboard generated:',panels.length,'panels');
