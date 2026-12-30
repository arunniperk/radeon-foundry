// Single-node dense MUL_MAT benchmark for the local 18e1bd7e HIP ABI.
#include "ggml.h"
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <random>
#include <string>
#include <vector>
using Floats = std::vector<float>;
using Bytes = std::vector<unsigned char>;
constexpr int cap = 8;
constexpr ggml_type types[] = {GGML_TYPE_Q4_K, GGML_TYPE_IQ2_XS};
struct Shape { const char * name; int k,m; };
constexpr Shape shapes[] = {{"attn_k",2560,512},{"attn_gate",2560,6144},
    {"attn_qkv",2560,10240},{"attn_q",2560,12288},{"ssm_out",6144,2560}};
static void check(bool ok, const char * msg) {
    if (!ok) { fprintf(stderr,"mmcut: %s\n",msg); exit(1); }
}
static std::mt19937 rng(29820);
static Floats input(size_t n) {
    Floats a(n);
    for (auto & x : a) x = std::uniform_real_distribution<float>(-1,1)(rng);
    return a;
}
// Amortize costly IQ grid search: randomly resample complete, valid 256-value blocks.
static Bytes weights(ggml_type t, Shape s) {
    constexpr int rows = 128;
    auto a = input(rows*s.k);
    Floats importance(s.k,1);
    size_t stride = ggml_row_size(t,s.k), block = ggml_type_size(t);
    Bytes pool(rows*stride), w(s.m*stride);
    check(ggml_quantize_chunk(t,a.data(),pool.data(),0,rows,s.k,importance.data()) == pool.size(),"quantization failed");
    for (size_t i=0;i<w.size();i+=block)
        memcpy(w.data()+i,pool.data()+(rng()%(pool.size()/block))*block,block);
    return w;
}
static double reference(ggml_type t, Shape s, const Bytes & w, const float * x, int row) {
    Floats a(s.k);
    ggml_get_type_traits(t)->to_float(w.data()+row*ggml_row_size(t,s.k),a.data(),s.k);
    double sum=0;
    for(int j=0;j<s.k;j++) sum+=double(a[j])*x[j];
    return sum;
}
using Costs = std::array<double,cap+1>;
static void accumulate(Costs & cost,int n,double q,double v) {
    for(int cut=0;cut<=cap;cut++) cost[cut]+=n<=cut?v:q;
}
static int best(const Costs & c) { return std::min_element(c.begin(),c.end())-c.begin(); }
#ifdef CPU_ONLY
int main() {
    Costs c{};
    for(int n=1;n<=10;n++) accumulate(c,n,4,n);
    check(best(c)==3,"cutoff test");
    for(auto t:types) for(auto s:shapes) {
        auto w=weights(t,s);
        auto x=input(s.k);
        double y=reference(t,s,w,x.data(),s.m-1);
        check(std::isfinite(y) && y!=0,"CPU dot test");
        fprintf(stderr,"CPU %s %s dot=%g\n",ggml_type_name(t),s.name,y);
    }
    ggml_quantize_free();
}
#else
#include "ggml-cuda.h"
#include "ggml-alloc.h"
#include <hip/hip_runtime_api.h>
#include <dlfcn.h>

// Interpose the three PLT calls in mm.cu. Preserve stock selection and all
// tensor/stream setup; only substitute the final launcher for forced trials.
struct ggml_backend_cuda_context;
struct ggml_cuda_mm_fusion_args_host;
#define ARGS ggml_backend_cuda_context & ctx, const ggml_tensor * w, const ggml_tensor * x, const ggml_tensor * ids, ggml_tensor * y, const ggml_cuda_mm_fusion_args_host * fusion
using Launch = void (*)(ARGS);
enum Path { Stock, MMQ, MMVQ, Few };
static const char * names[]={"stock","mmq","mmvq","mmq_few"};
static Launch real[4];
static Path mode, observed;
static int calls;
static void dispatch(Path path, ARGS) {
    check(!ids && !fusion && (mode!=MMVQ || x->ne[1]<=cap),"unexpected dispatch");
    observed=path;
    ++calls;
    real[mode==Stock?path:mode](ctx,w,x,ids,y,fusion);
}
#define WRAP(fn,path) void fn(ARGS) { dispatch(path,ctx,w,x,ids,y,fusion); }
WRAP(ggml_cuda_mul_mat_q,MMQ)
WRAP(ggml_cuda_mul_mat_vec_q,MMVQ)
WRAP(ggml_cuda_mul_mat_q_few,Few)
static void resolve(Path p, Launch fn) {
    Dl_info info{};
    check(dladdr(reinterpret_cast<void *>(fn),&info) && info.dli_sname,"missing wrapper symbol");
    real[p]=reinterpret_cast<Launch>(dlsym(RTLD_NEXT,info.dli_sname));
    check(real[p] && real[p]!=fn,"incompatible HIP launcher ABI");
}
static double error(const Floats & a,const Floats & b,double & peak) {
    double diff=0,norm=0;
    peak=0;
    for(size_t i=0;i<a.size();i++) {
        double d=double(a[i])-b[i];
        diff+=d*d; norm+=double(a[i])*a[i]; peak=std::max(peak,std::abs(d));
    }
    check(norm>0 && std::isfinite(norm+diff),"nonfinite or zero output");
    return sqrt(diff/norm);
}
static bool bench(ggml_backend_t backend,ggml_type t,Shape s,int n,const Bytes & data,const Floats & in,Costs & cost,double & baseline) {
    auto ctx=ggml_init({1024*1024,nullptr,true});
    check(ctx,"context allocation");
    auto w=ggml_new_tensor_2d(ctx,t,s.k,s.m);
    auto x=ggml_new_tensor_2d(ctx,GGML_TYPE_F32,s.k,n);
    auto y=ggml_mul_mat(ctx,w,x);
    auto graph=ggml_new_graph_custom(ctx,16,false);
    ggml_build_forward_expand(graph,y);
    auto buf=ggml_backend_alloc_ctx_tensors(ctx,backend);
    check(buf,"device allocation");
    ggml_backend_tensor_set(w,data.data(),0,data.size());
    ggml_backend_tensor_set(x,in.data(),0,ggml_nbytes(x));
    auto run=[&](Path p,int reps) {
        mode=p; calls=0;
        auto start=std::chrono::steady_clock::now();
        for(int i=0;i<reps;i++) check(ggml_backend_graph_compute_async(backend,graph)==GGML_STATUS_SUCCESS,"graph compute");
        ggml_backend_synchronize(backend);
        auto elapsed=std::chrono::steady_clock::now()-start;
        check(calls==reps,"launcher bypassed; check ABI, graph settings and dispatch");
        return std::chrono::duration<double,std::micro>(elapsed).count()/reps;
    };
    int count=n<=cap?3:2;
    Floats ref,actual,stock;
    for(int col=0;col<n;col++) for(int r=0;r<64;r++)
        ref.push_back(reference(t,s,data,in.data()+col*s.k,r*(s.m-1)/63));
    double rel[3]{},peak[3]{},cpu[3]{};
    bool valid=true;
    for(int p=0;p<count;p++) {
        ggml_backend_tensor_memset(y,255,0,ggml_nbytes(y));
        run(Path(p),6);
        Floats out(s.m*n);
        ggml_backend_tensor_get(y,out.data(),0,ggml_nbytes(y));
        if(!p) stock=out;
        rel[p]=error(stock,out,peak[p]);
        actual.clear();
        for(int col=0;col<n;col++) for(int r=0;r<64;r++) actual.push_back(out[col*s.m+r*(s.m-1)/63]);
        double unused;
        cpu[p]=error(ref,actual,unused);
        valid &= rel[p]<=0.002 && peak[p]<=0.1 && cpu[p]<=0.02;
    }
    std::array<double,9> times[3];
    for(int round=0;round<9;round++) for(int j=0;j<count;j++) {
        int p=(round+j)%count;
        times[p][round]=run(Path(p),64);
    }
    for(int p=0;p<count;p++) {
        auto & a=times[p]; std::sort(a.begin(),a.end());
        printf("%s,%s,%d,%d,%d,%s,%s,%.5f,%.5f,%.5f,%.7g,%.7g,%.7g,%d\n",ggml_type_name(t),s.name,s.k,s.m,n,names[observed],names[p],a[4],a[2],a[6],rel[p],peak[p],cpu[p],valid);
    }
    fflush(stdout);
    baseline+=times[0][4];
    accumulate(cost,n,times[1][4],count==3?times[2][4]:0);
    ggml_backend_buffer_free(buf); ggml_free(ctx);
    return valid;
}
int main() {
    resolve(MMQ,ggml_cuda_mul_mat_q); resolve(MMVQ,ggml_cuda_mul_mat_vec_q); resolve(Few,ggml_cuda_mul_mat_q_few);
    hipDeviceProp_t prop{};
    check(hipGetDeviceProperties(&prop,0)==hipSuccess && std::string(prop.gcnArchName).substr(0,7)=="gfx1201","expected gfx1201 device 0");
    fprintf(stderr,"%s %s; median of 9 batches of 64, host elapsed including synchronization\n",prop.name,prop.gcnArchName);
    auto backend=ggml_backend_cuda_init(0);
    check(backend,"HIP init");
    puts("type,projection,K,M,N,stock_path,mode,median_us,p25_us,p75_us,relative_l2,max_abs,cpu_relative_l2,case_ok");
    bool ok=true;
    for(auto t:types) {
        Costs total{}; double base=0; bool valid=true;
        for(auto s:shapes) {
            auto w=weights(t,s); auto x=input(10*s.k);
            Costs c{}; double b=0; bool good=true;
            for(int n=1;n<=10;n++) good &= bench(backend,t,s,n,w,x,c,b);
            if(good) fprintf(stderr,"%s %s MMVQ through N=%d\n",ggml_type_name(t),s.name,best(c));
            for(int i=0;i<=cap;i++) total[i]+=c[i];
            base+=b; valid &= good;
        }
        if(valid) fprintf(stderr,"%s equal case weights: MMVQ through N=%d, then MMQ; summed stock %.2f us, tuned %.2f us (%.3fx)\n",ggml_type_name(t),best(total),base,total[best(total)],base/total[best(total)]);
        else fprintf(stderr,"%s numerical failure; no recommendation\n",ggml_type_name(t));
        ok &= valid;
    }
    ggml_backend_free(backend); ggml_quantize_free();
    return ok?0:1;
}
#endif
