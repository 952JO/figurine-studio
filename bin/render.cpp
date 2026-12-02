#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#ifdef _WIN32
#include <io.h>
#include <fcntl.h>
#endif
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>

using V=std::array<float,3>;
float dot(V a,V b){ return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]; }
struct G {V pos; V axis[3]; float alpha,sh[3][16];};
struct S {float x,y,z,a,b,c,opacity; V rgb; int left,right,top,bottom;};
#ifdef _WIN32
int wmain(int argc,wchar_t** argv){
 _setmode(_fileno(stdout),_O_BINARY);
#else
int main(int argc,char** argv){
#endif
 if(argc!=3)return 1;
 std::ifstream ply{std::filesystem::path(argv[1]),std::ios::binary};
 std::ifstream cams{std::filesystem::path(argv[2])};std::string line; int count=0,fields=0;
 while(std::getline(ply,line)){if(line.rfind("element vertex ",0)==0)count=std::stoi(line.substr(15));if(line.rfind("property float ",0)==0)fields++;if(line.rfind("end_header",0)==0)break;}
 if(count<=0||fields!=62)return 2;
 std::vector<G> gs(count);
 for(auto& g:gs){float f[62];if(!ply.read((char*)f,sizeof(f)))return 3;
  for(int k=0;k<3;k++){g.pos[k]=f[k];g.sh[k][0]=f[6+k];for(int j=1;j<16;j++)g.sh[k][j]=f[9+15*k+j-1];}
  g.alpha=1/(1+std::exp(-f[54]));float w=f[58],x=f[59],y=f[60],z=f[61];
  g.axis[0]={1-2*(y*y+z*z),2*(x*y+w*z),2*(x*z-w*y)};
  g.axis[1]={2*(x*y-w*z),1-2*(x*x+z*z),2*(y*z+w*x)};
  g.axis[2]={2*(x*z+w*y),2*(y*z-w*x),1-2*(x*x+y*y)};
  for(int k=0;k<3;k++)for(auto& v:g.axis[k])v*=std::exp(f[55+k]);
 }
 int W,H,N;float fx,fy,cx,cy,k1,k2,p1,p2;cams>>W>>H>>N>>fx>>fy>>cx>>cy>>k1>>k2>>p1>>p2;
 if(!cams || W<1 || H<1 || N<1 || W>8192 || H>8192)return 5;
 const int tile=32,ntx=(W+tile-1)/tile,nty=(H+tile-1)/tile;std::vector<float> lut(4097);
 for(int i=0;i<=4096;i++)lut[i]=std::exp(-0.5f*i*12/4096);
 for(int n=0;n<N;n++){V R[3],C;for(auto& row:R)for(auto& v:row)cams>>v;for(auto& v:C)cams>>v; if(!cams)return 5;
  std::vector<S> splats;splats.reserve(count);
  for(const auto& g:gs){V d={g.pos[0]-C[0],g.pos[1]-C[1],g.pos[2]-C[2]};float Z=dot(R[2],d);
   if(Z<=0.001f||g.alpha<1.f/255)continue;
   float u=dot(R[0],d)/Z,v=dot(R[1],d)/Z;if(std::abs(u)>1.1||std::abs(v)>1.1)continue;
   float t=u*u+v*v,rad=1+k1*t+k2*t*t,dx=fx*(u*rad+2*p1*u*v+p2*(t+2*u*u))+cx,dy=fy*(v*rad+p1*(t+2*v*v)+2*p2*u*v)+cy;
   float dr=2*(k1+2*k2*t),ju=rad+dr*u*u+2*p1*v+6*p2*u,jv=dr*u*v+2*p1*u+2*p2*v,jw=rad+dr*v*v+6*p1*v+2*p2*u;
   float a=.3f,b=0,c=.3f;
   for(auto ax:g.axis){float zz=dot(R[2],ax),du=(dot(R[0],ax)-u*zz)/Z,dv=(dot(R[1],ax)-v*zz)/Z;
    float sx=fx*(ju*du+jv*dv),sy=fy*(jv*du+jw*dv);a+=sx*sx;b+=sx*sy;c+=sy*sy;}
   float det=a*c-b*b;if(!(det>1e-8f))continue;
   float sigma=std::min(3.45f,std::sqrt(std::max(0.f,2*std::log(255*g.alpha))));float rx=sigma*std::sqrt(a),ry=sigma*std::sqrt(c);
   if(dx+rx<0||dx-rx>=W||dy+ry<0||dy-ry>=H)continue;
   S s={dx,dy,Z,c/det,-b/det,a/det,g.alpha};
   s.left=(int)std::max(0.f,dx-rx);s.right=(int)std::min(float(W-1),std::ceil(dx+rx));s.top=(int)std::max(0.f,dy-ry);s.bottom=(int)std::min(float(H-1),std::ceil(dy+ry));
   float inv=1/std::sqrt(dot(d,d)),x=d[0]*inv,y=d[1]*inv,z=d[2]*inv;
   float sh[]={.28209479f,-.48860251f*y,.48860251f*z,-.48860251f*x,1.09254843f*x*y,-1.09254843f*y*z,.31539157f*(3*z*z-1),-1.09254843f*x*z,.54627422f*(x*x-y*y),-.59004359f*y*(3*x*x-y*y),2.89061144f*x*y*z,-.4570458f*y*(5*z*z-1),.37317633f*z*(5*z*z-3),-.4570458f*x*(5*z*z-1),1.44530572f*z*(x*x-y*y),-.59004359f*x*(x*x-3*y*y)};
   for(int k=0;k<3;k++){float co=.5f;for(int j=0;j<16;j++)co+=sh[j]*g.sh[k][j];s.rgb[k]=std::max(0.f,co);}splats.push_back(s);
  }
  std::sort(splats.begin(),splats.end(),[](const S& a,const S& b){return a.z<b.z;});
  std::vector<std::vector<int>> tiles(ntx*nty);
  for(int i=0;i<(int)splats.size();i++){auto& s=splats[i];for(int y=s.top/tile;y<=s.bottom/tile;y++)for(int x=s.left/tile;x<=s.right/tile;x++)tiles[y*ntx+x].push_back(i);}
  std::vector<unsigned char> rgb(W*H*4);
  #pragma omp parallel for schedule(dynamic,4)
  for(int idx=0;idx<ntx*nty;idx++){float trans[1024],acc[1024][3]={};std::fill(trans,trans+1024,1.f);
   int x0=idx%ntx*tile,y0=idx/ntx*tile;
   for(int id:tiles[idx]){auto& s=splats[id];for(int y=std::max(y0,s.top);y<=std::min(y0+31,s.bottom);y++){
    float dy=y-s.y;for(int x=std::max(x0,s.left);x<=std::min(x0+31,s.right);x++){int pos=(y-y0)*tile+x-x0;if(trans[pos]<.0005f)continue;float dx=x-s.x,q=s.a*dx*dx+2*s.b*dx*dy+s.c*dy*dy;if(q>=12||q<0)continue;
     float alpha=std::min(.99f,s.opacity*lut[(int)(q*(4096.f/12))]);if(alpha<1.f/255)continue;
     float w=trans[pos]*alpha;for(int k=0;k<3;k++)acc[pos][k]+=w*s.rgb[k];trans[pos]*=1-alpha;}}}
   for(int y=y0;y<std::min(H,y0+tile);y++)for(int x=x0;x<std::min(W,x0+tile);x++){
   int ii=(y-y0)*tile+x-x0;float alpha=1-trans[ii];int off=(y*W+x)*4;
   for(int k=0;k<3;k++)rgb[off+k]=(unsigned char)(255*std::clamp(acc[ii][k]/std::max(alpha,1e-8f),0.f,1.f)+.5f);
   rgb[off+3]=(unsigned char)(alpha*255+.5f);}}
   if(fwrite(rgb.data(),1,rgb.size(),stdout)!=rgb.size())return 4;
   }return 0;}