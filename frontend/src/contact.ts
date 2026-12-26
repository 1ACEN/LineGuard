import * as T from 'three'
import { FullScreenQuad } from 'three/addons/postprocessing/Pass.js'

// Estimate contact shadows from opposite pairs of depth samples. Slopes on a
// single flat panel cancel out, while concave joints and fittings darken.
export function contactPass(renderer: T.WebGLRenderer) {
  const target = new T.WebGLRenderTarget(1, 1, {
    depthTexture: new T.DepthTexture(1, 1),
    samples: 4,
    type: T.HalfFloatType,
  })
  const size = new T.Vector2()
  const material = new T.ShaderMaterial({
    uniforms: {
      frame: { value: target.texture },
      depthMap: { value: target.depthTexture },
      size: { value: size },
    },
    depthWrite: false,
    depthTest: false,
    vertexShader: `
      varying vec2 coords;
      void main(){
        coords=uv;
        gl_Position=vec4(position.xy,0.,1.);
      }`,
    fragmentShader: `
      varying vec2 coords;
      uniform sampler2D frame, depthMap;
      uniform vec2 size;
      float distanceAt(vec2 p){
        float depth=texture2D(depthMap,p).x;
        return 8./(80.-79.9*depth);
      }
      float sampleAt(vec2 uv,float dist,float radius){
        float delta=dist-distanceAt(uv);
        return clamp(delta/radius,-1.,1.)*(1.-smoothstep(.2,.8,abs(delta)));
      }
      void main(){
        vec4 color=texture2D(frame,coords);
        if(color.a<.001)discard;
        float dist=distanceAt(coords);
        float shadow=0.;
        vec2 dir=vec2(1.,0.);
        for(int i=0;i<12;i++){
          float radius=.026+.014*float(i);
          vec2 offset=dir*radius*size.y/(size*dist*.48);
          float curvature=sampleAt(coords+offset,dist,radius)+sampleAt(coords-offset,dist,radius);
          shadow+=max(0.,curvature-.11);
          dir=mat2(-.737,.676,-.676,-.737)*dir;
        }
        color.rgb*=max(.22,1.-shadow*.061);
        gl_FragColor=color;
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  })
  const quad = new FullScreenQuad(material)
  return {
    draw(scene: T.Scene, camera: T.Camera) {
      renderer.getDrawingBufferSize(size)
      target.setSize(size.x, size.y)
      renderer.setRenderTarget(target)
      renderer.render(scene, camera)
      renderer.setRenderTarget(null)
      quad.render(renderer)
    },
    dispose() {
      target.dispose()
      quad.dispose()
      material.dispose()
    },
  }
}
