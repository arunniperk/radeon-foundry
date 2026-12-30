#include "backend.hpp"
#include "llama.h"
#include <algorithm>
#include <charconv>
#include <chrono>
#include <climits>
#include <cstdlib>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

using Clock = std::chrono::steady_clock;
constexpr int context = 32768;

static bool parse(const std::string &line, int &limit, std::string &prompt) {
    const auto split = line.find(' ');
    if (split == std::string::npos) return false;
    const char *end = line.data() + split;
    auto result = std::from_chars(line.data(), end, limit);
    if (result.ec == std::errc::result_out_of_range && line[0] != '-') limit = context;
    else if (result.ec != std::errc{} || limit < 1) return false;
    const auto size = line.size() - split - 1;
    if (result.ptr != end || !size || size % 2) return false;
    prompt.resize(size / 2);
    for (size_t i = 0; i < prompt.size(); ++i) {
        const char *p = end + 1 + 2*i;
        unsigned char byte;
        auto hex = std::from_chars(p, p+2, byte, 16);
        if (hex.ec != std::errc{} || hex.ptr != p+2) return false;
        prompt[i] = static_cast<char>(byte);
    }
    return true;
}

static void emit(const llama_vocab *vocab, int id) {
    static constexpr char digits[] = "0123456789abcdef";
    std::string piece(128, '\0');
    int n = llama_token_to_piece(vocab, id, piece.data(), piece.size(), 0, true);
    if (n < 0) {
        piece.resize(-n);
        n = llama_token_to_piece(vocab, id, piece.data(), piece.size(), 0, true);
        if (n < 0) throw std::runtime_error("token conversion failed");
    }
    std::string record = "T ";
    for (int i = 0; i < n; ++i) {
        unsigned char b = piece[i];
        record += digits[b >> 4];
        record += digits[b & 15];
    }
    std::cout << record << std::endl;
}

int main(int argc, char **argv) try {
    if (argc != 4) {
        std::cerr << "usage: gemma-worker05 MODEL.gguf DRAFT.gguf RANKING.txt\n";
        return 2;
    }
    unsetenv("RF_LEARN_ROUTES");
    setenv("MOFU_G4MOE_PLACEMENT", "uniform", 1);
    setenv("MOFU_G4MOE_VERIFY_GRAPH", "1", 1);
    setenv("MOFU_G4MOE_PROFILE", "0", 1);
    g4moe::Options opts;
    opts.model_path = argv[1];
    opts.draft_path = argv[2];
    opts.expert_ranking = argv[3];
    opts.context = context;
    opts.vram_budget = 13984ULL << 20;
    opts.batch = 64;
    opts.threads = 8;
    opts.graph = opts.elastic_kv = true;
    opts.compact_logits = false;

    auto params = llama_model_default_params();
    params.vocab_only = true;
    params.n_gpu_layers = 0;
    std::unique_ptr<llama_model, decltype(&llama_model_free)> model(
        llama_model_load_from_file(argv[1], params), llama_model_free);
    if (!model) return 4;
    auto vocab = llama_model_get_vocab(model.get());
    auto engine = g4moe::Engine::create(opts);
    auto check = [&](int id) {
        if (id < 0 || id >= engine->vocab()) throw std::runtime_error("invalid token");
    };
    std::vector<int> prompt(context);
    std::string line, text;
    std::cout << std::fixed << "READY" << std::endl;
    while (std::getline(std::cin, line)) {
        int limit;
        if (!parse(line, limit, text)) {
            std::cout << "ERROR request" << std::endl;
            continue;
        }
        int n = text.size() > INT_MAX ? -1 : llama_tokenize(
            vocab, text.data(), text.size(), prompt.data(), context, false, true);
        if (n < 0 || limit > context - n - 4) {
            std::cout << "ERROR context" << std::endl;
            continue;
        }
        if (!n || prompt[0] != 2) {
            std::cout << "ERROR prompt" << std::endl;
            continue;
        }

        engine->reset();
        int id = -1, pos = n, count = 0;
        engine->forward(prompt.data(), n, 0, nullptr, &id);
        const auto start = Clock::now();
        auto output = [&](int token) {
            check(token);
            id = token;
            emit(vocab, id);
            ++count;
            return id == 106 || llama_vocab_is_eog(vocab, id);
        };
        bool stop = output(id);
        while (!stop && count < limit) {
            int seq[4] = {id}, pred[4] = {};
            int depth = std::min(3, limit - count - 1);
            for (int j = 0; j < depth; ++j) {
                seq[j+1] = engine->draft_step(seq[j], pos+j, j);
                check(seq[j+1]);
            }
            int accepted = 0;
            if (depth) {
                engine->verify_batch(seq, depth+1, pos, nullptr, pred);
                while (accepted < depth && pred[accepted] == seq[accepted+1]) ++accepted;
                engine->commit_verify(pos+accepted, accepted);
            } else {
                engine->forward(seq, 1, pos, nullptr, pred);
            }
            pos += accepted + 1;
            // Only verified predictions go on the wire, including the stop piece.
            for (int j = 0; j <= accepted && !stop; ++j) stop = output(pred[j]);
        }
        double seconds = std::chrono::duration<double>(Clock::now() - start).count();
        std::cout << "DONE " << n << ' ' << count << ' ' << seconds << ' '
                  << (stop ? "stop" : "length") << std::endl;
    }
} catch (const std::exception &error) {
    std::cerr << error.what() << '\n';
    return 10;
}
