// Step icons for the dataset slides (white, grey, orange, slate). Run: node slides/scripts/make_icons.js
const React=require('react'),RDS=require('react-dom/server'),sharp=require('sharp');
const fa=require('react-icons/fa'),gi=require('react-icons/gi'),tb=require('react-icons/tb');
const I={zones:tb.TbMap2,load:fa.FaCity,gen:fa.FaIndustry,tx:gi.GiPylon,goal:fa.FaLandmark,ess:tb.TbBatteryCharging2,winter:fa.FaSnowflake};
const C={white:'#FFFFFF',grey:'#A7A39D',orange:'#BF5700',slate:'#333F48'};
(async()=>{for(const [k,Ic] of Object.entries(I)) for(const [cn,cv] of Object.entries(C)){
 const svg=RDS.renderToStaticMarkup(React.createElement(Ic,{size:512,color:cv}));
 await sharp(Buffer.from(svg)).resize(512,512).png().toFile(require('path').join(__dirname,'..','figures','icons',`${k}_${cn}.png`));}})();
