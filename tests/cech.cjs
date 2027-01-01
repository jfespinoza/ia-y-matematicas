const assert = require("node:assert/strict");
const {complex,threshold} = require("../assets/cech.js");
const pts=rows=>rows.map(([x,y])=>({x,y}));
const summary=(points,r)=>{
  const {edges,faces,b0,b1}=complex(pts(points),r);
  return [edges.length,faces.length,b0,b1];
};
const tri=[[0,0],[2,0],[1,Math.sqrt(3)]];
assert.deepEqual(summary(tri,.99),[0,0,3,0]);
assert.deepEqual(summary(tri,1),[3,0,1,1]);
assert.deepEqual(summary(tri,2/Math.sqrt(3)),[3,1,1,0]);
assert.equal(threshold(...pts([[0,0],[2,0],[1,.1]])),1);
assert.equal(threshold(...pts([[0,0],[2,0],[1,0]])),1);
const sq=[[0,0],[0,2],[2,0],[2,2]];
assert.deepEqual(summary(sq,1),[4,0,1,1]);
assert.deepEqual(summary(sq,Math.SQRT2),[6,4,1,0]);
assert.deepEqual(summary([...tri,...tri.map(([x,y])=>[x+10,y])],1),[6,0,2,2]);
console.log("Čech y homología en dimensión uno OK");
