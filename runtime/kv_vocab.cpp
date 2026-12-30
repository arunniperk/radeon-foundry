#include "llama.h"
#include <iostream>
#include <vector>
int main(int argc,char** argv) {
    if(argc!=3)return 1;
    auto opt=llama_model_default_params();opt.vocab_only=true;opt.n_gpu_layers=0;
    auto model=llama_model_load_from_file(argv[1],opt);if(!model)return 2;
    auto vocab=llama_model_get_vocab(model);
    std::vector<int> ids(32768);
    if(std::string(argv[2])=="encode") {
        std::string s((std::istreambuf_iterator<char>(std::cin)),{});
        int n=llama_tokenize(vocab,s.data(),s.size(),ids.data(),ids.size(),false,true);
        if(n<=0||n>32700)return 3;
        for(int i=0;i<n;i++)std::cout<<ids[i]<<' ';
    } else {
        int id;char buf[8192];while(std::cin>>id){
            if(id<0||id>=llama_vocab_n_tokens(vocab))return 4;
            if(llama_vocab_is_eog(vocab,id))break;
            int n=llama_token_to_piece(vocab,id,buf,sizeof(buf),0,true);if(n<0)return 5;
            std::cout.write(buf,n);
        }
    }
    llama_model_free(model);
}
