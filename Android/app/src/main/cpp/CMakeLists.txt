cmake_minimum_required(VERSION 3.22.1)

project("comfort_embedding" LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# 수정: 프로젝트 루트의 llama.cpp 경로
set(
        LLAMA_SRC
        ${CMAKE_CURRENT_LIST_DIR}/../../../../third_party/llama.cpp
)

set(LLAMA_BUILD_MTMD ON CACHE BOOL "" FORCE)
set(MTMD_VIDEO OFF CACHE BOOL "" FORCE)

# 수정: llama.cpp 자체를 하위 CMake 프로젝트로 추가
add_subdirectory(
        ${LLAMA_SRC}
        build-llama
)

#JNI library
add_library(
        comfort_llama
        SHARED
        llama_jni.cpp
        embedding_engine.cpp
        generation_engine.cpp
)

# 수정: llama.cpp header 접근
target_include_directories(
        comfort_llama
        PRIVATE
        ${LLAMA_SRC}
        ${LLAMA_SRC}/common
        ${LLAMA_SRC}/include
        ${LLAMA_SRC}/ggml/include
        ${LLAMA_SRC}/ggml/src
)

# 수정: llama + common + Android log 연결
target_link_libraries(
        comfort_llama
        llama
        mtmd
        llama-common
        android
        log
)