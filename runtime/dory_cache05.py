"""Build an isolated one-token graph with precomputed Dory conditioning projections."""
from pathlib import Path
import hashlib
import os
import shlex
import subprocess
from dory05 import ROOT

OWNER = r'''
namespace {
// Retain the materialized projections exactly as long as the decode graph.
struct rf_projections final : llm_graph_input_i {
    ggml_context_ptr ctx;
    ggml_backend_buffer_ptr buffer;
    std::vector<ggml_tensor *> rows;
    void set_input(const llama_ubatch *) override {}
    bool can_reuse(const llm_graph_params &) override { return true; }
};
// Only needed while building this graph. No sharing between requests or threads.
thread_local rf_projections * rf_active = nullptr;
struct rf_scope {
    rf_projections * previous = rf_active;
    rf_scope() { rf_active = nullptr; }
    ~rf_scope() { rf_active = previous; }
};
}
'''

PREPARE = r'''
    rf_scope scope;
    if (n_tokens == 1 && sched && loras && loras->empty()) {
        auto * backend = ggml_backend_sched_get_backend(sched, 0);
        auto * device = ggml_backend_get_device(backend);
        auto saved = std::make_unique<rf_projections>();
        saved->ctx.reset(ggml_init({16*1024*1024, nullptr, true}));
        auto * original = ctx0;
        ctx0 = saved->ctx.get();
        auto * graph0 = ggml_new_graph_custom(ctx0, 8192, false);
        std::vector<ggml_tensor *> conds;
        for (uint32_t k = 0; k < model.n_loops; k++) {
            conds.push_back(build_condition(float(k+1)/model.n_loops, budget));
        }
        for (size_t i = model.n_input; i < model.cond.size(); i++) {
            const auto & mod = model.cond[i];
            auto * cond = conds[std::min<size_t>((i-model.n_input)/model.n_recurrent, conds.size()-1)];
            for (auto * proj : {&mod.gamma, &mod.beta, &mod.gate, &mod.adapter_gate}) {
                ggml_tensor * out = proj->weight ? build_linear(*proj, cond) : nullptr;
                if (out) ggml_build_forward_expand(graph0, out);
                saved->rows.push_back(out);
            }
        }
        ctx0 = original;
        for (int i=0; i<ggml_graph_n_nodes(graph0); ++i) {
            auto * op = ggml_graph_node(graph0, i);
            if (!ggml_backend_supports_op(backend, op)) throw std::runtime_error("unsupported projection operation");
            for (auto * src : op->src) {
                if (src && src->buffer && ggml_backend_buft_get_device(ggml_backend_buffer_get_type(src->buffer)) != device)
                    throw std::runtime_error("projection on another device");
            }
        }
        saved->buffer.reset(ggml_backend_alloc_ctx_tensors(saved->ctx.get(), backend));
        if (!saved->buffer || ggml_backend_graph_compute(backend, graph0) != GGML_STATUS_SUCCESS)
            throw std::runtime_error("projection cache preparation failed");
        ggml_backend_synchronize(backend);
        for (auto & row : saved->rows) {
            if (!row) continue;
            auto * leaf = ggml_dup_tensor(ctx0, row);
            leaf->buffer = row->buffer;
            leaf->data = row->data;
            row = leaf;
        }
        fprintf(stderr, "RF_DORY_CACHE05 layers=%zu\n", saved->rows.size()/4);
        rf_active = saved.get();
        res->add_input(std::move(saved));
    }
'''


def transform(raw):
    if hashlib.sha256(raw).hexdigest()!='4f9af1aa26fe48c897e7e4b0c5f71a2f7d4e4d8c858f8e9e550b2c0d06bb4ccc':
        raise ValueError('Unexpected Dory model source')
    text=raw.decode().replace('void llama_model_dory2::load_arch_hparams',OWNER+'\nvoid llama_model_dory2::load_arch_hparams')
    text=text.replace('    std::vector<ggml_tensor *> conditions;',PREPARE+'\n    std::vector<ggml_tensor *> conditions;')
    for index,name in enumerate(('gamma','beta','gate','adapter_gate')):
        expr=f'build_linear(c.{name}, condition)'
        if text.count(expr)!=1:raise ValueError(name)
        text=text.replace(expr,f'(rf_active ? rf_active->rows.at((il-model.n_input)*4+{index}) : {expr})')
    return text


def build():
    base=ROOT/'hip'
    dest=ROOT/'projection'
    dest.mkdir(exist_ok=True)
    tools=ROOT.parents[2]/'build/rf-release-test/tools/python'
    lib='bin/libllama.so.1.1.0'
    commands=subprocess.check_output([tools/'bin/ninja','-t','commands',lib],cwd=base,
                         env=dict(os.environ,PYTHONPATH=str(tools)),text=True).splitlines()
    source=ROOT/'src/src/models/dory2.cpp'
    local=dest/'dory2.cpp'
    local.write_text(transform(source.read_bytes()))
    unity,=[p for p in (base/'src/CMakeFiles/llama.dir/Unity').glob('*.cxx') if str(source) in p.read_text()]
    copy=dest/unity.name
    copy.write_text(unity.read_text().replace(str(source),str(local)))
    line,=[c for c in commands if c.endswith(str(unity))]
    args=shlex.split(line)
    obj=args[args.index('-o')+1]
    new=str(dest/'projection.o')
    subprocess.run([*[s.replace(obj,new) for s in args[:-1]],'-I'+str(source.parent),copy],cwd=base,check=True)
    link,=[c for c in commands if f'-o {lib} ' in c and obj in c]
    args=shlex.split(link.removeprefix(': && ').removesuffix(' && :'))
    args[args.index(obj)]=new
    tmp=dest/'libllama.so.1.tmp'
    args[args.index('-o')+1]=str(tmp)
    subprocess.run([s for s in args if not s.startswith('-Wl,--dependency-file=')],cwd=base,check=True)
    tmp.replace(dest/'libllama.so.1')


if __name__=='__main__':build()
