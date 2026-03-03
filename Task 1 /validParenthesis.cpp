#include <bits/stdc++.h>
using namespace std;

class Solution {
public:
    bool isValid(string s) {
        stack<char> st;
        auto isOpen = [](char c){ return c=='(' || c=='{' || c=='['; };
        auto matchOpen = [](char close){
            if (close==')') return '(';
            if (close=='}') return '{';
            return '[';
        };
        for(char c: s){
            if(isOpen(c)) st.push(c);
            else{
                if(st.empty() || st.top()!=matchOpen(c)) return false;
                st.pop();
            }
        }
        return st.empty();
    }
};
