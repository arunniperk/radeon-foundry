#include "ggml.h"
#include "ggml-alloc.h"
#include "ggml-backend.h"
#include "ggml-cpu.h"
#include "ggml-cuda.h"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <vector>

static std::vector<float> evaluate(ggml_backend_t backend, int tokens) {
    auto ctx = ggml_init({8*1024*1024,nullptr,true});
    auto tensor = [&](int width) { return ggml_new_tensor_4d(ctx,GGML_TYPE_F32,width,96,tokens,1); };
    auto q=tensor(64), k=tensor(64), v=tensor(32), g=tensor(1), beta=tensor(1);
    auto state=ggml_new_tensor_4d(ctx,GGML_TYPE_F32,64,32,96,1);
    auto out=ggml_gated_delta_net_ext(ctx,q,k,v,g,beta,state,nullptr,nullptr,nullptr,nullptr,false);
    GGML_ASSERT(ggml_backend_supports_op(backend,out));
    auto graph=ggml_new_graph(ctx);
    ggml_build_forward_expand(graph,out);
    auto buf=ggml_backend_alloc_ctx_tensors(ctx,backend);
    GGML_ASSERT(buf);
    int j=0;
    for (auto t : {q,k,v,g,beta,state}) {
        std::vector<float> data(ggml_nelements(t));
        for (auto &x : data) {
            x=0.12f*std::sin(++j*0.3781);
            if(t==g) x-=0.2f;
            if(t==beta) x+=0.55f;
        }
        ggml_backend_tensor_set(t,data.data(),0,ggml_nbytes(t));
    }
    GGML_ASSERT(ggml_backend_graph_compute(backend,graph)==GGML_STATUS_SUCCESS);
    std::vector<float> result(ggml_nelements(out));
    ggml_backend_tensor_get(out,result.data(),0,ggml_nbytes(out));
    ggml_backend_buffer_free(buf);
    ggml_free(ctx);
    return result;
}

int main() {
    auto cpu=ggml_backend_cpu_init(), gpu=ggml_backend_cuda_init(0);
    GGML_ASSERT(cpu && gpu);
    for(int n : {1,3,17,128}) {
        auto a=evaluate(cpu,n), b=evaluate(gpu,n);
        float maxerr=0;
        for(size_t i=0;i<a.size();++i) {
            if(!std::isfinite(a[i]) || !std::isfinite(b[i])) return 1;
            maxerr=std::max(maxerr,std::abs(a[i]-b[i]));
        }
        printf("tokens=%d values=%zu max_abs=%g\n",n,a.size(),maxerr);
        if(maxerr>1e-5f) return 2;
    }
    ggml_backend_free(gpu);
    ggml_backend_free(cpu);
}
