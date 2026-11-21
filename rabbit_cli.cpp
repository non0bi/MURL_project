#include "src/cpp_modules/src/main.cpp"
#include <iostream>
#include <string>
int main() {
  std::string line;
  while (std::getline(std::cin, line)) {
    if (line.empty()) continue;
    std::cout << mainProcess(line.c_str(), GET_MOVE) << std::endl;
  }
  return 0;
}
