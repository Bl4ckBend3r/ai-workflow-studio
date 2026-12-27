import {animationStudio} from './animationStudio.mjs'

export function codeReel(edge){
  const project=animationStudio(edge)
  const {workflow}=project
  const script=workflow.nodes.find(node=>node.id==='script').data
  const components=[
    {kind:'kinetic',title:'Sekret zapylania'},
    {kind:'motion',title:'Nektar'},
    {kind:'diagram',title:'Droga pyłku',steps:['Pręciki','Włoski pszczoły','Drugi kwiat']},
    {kind:'motion',title:'Następny przystanek'},
    {kind:'statistics',title:'Dwa etapy przenoszenia',bars:[{label:'Pobranie pyłku',value:50},{label:'Przeniesienie',value:100}]},
    {kind:'diagram',title:'Nowa roślina',steps:['Zapłodnienie','Nasiono','Kiełkowanie']}
  ]
  script.studio={style:'code',duration:30}
  script.board=script.board.map((scene,i)=>({...scene,illustration:{style:'code',code:components[i]},
    visual:{renderer:'hyperframes-2',overlay:'none'}}))
  project.name=workflow.name='Code-Based Video · 30 s'
  workflow.budget={maxRequests:1,maxTokens:2048}
  return project
}
