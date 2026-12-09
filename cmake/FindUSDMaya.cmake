# SPDX-License-Identifier: BSD-3-Clause
# Find OpenUSD, Hydra, TBB, Python, OpenSubdiv, OpenEXR, OpenImageIO, and MaterialX
# from an Autodesk Maya + MayaUSD devkit installation.

if(MAYA_USD_ROOT AND EXISTS "${MAYA_USD_ROOT}")
  if(NOT MAYA_ROOT AND DEFINED ENV{MAYA_LOCATION})
    set(MAYA_ROOT "$ENV{MAYA_LOCATION}")
  endif()

  if(MAYA_ROOT AND EXISTS "${MAYA_ROOT}")
    set(MAYA_LOCATION "${MAYA_ROOT}")
  else()
    message(FATAL_ERROR "MAYA_ROOT must be set to your Maya installation directory (e.g. C:/Program Files/Autodesk/Maya2027)")
  endif()

  # Required by Autodesk MayaUSD's pxrConfig.cmake and OpenImageIOConfig.cmake.
  set(PXR_USD_LOCATION "${MAYA_USD_ROOT}")

  # Ensure Maya's Python 3 headers/lib are resolved cleanly by pxrConfig.cmake.
  if(NOT DEFINED Python3_EXECUTABLE AND EXISTS "${MAYA_LOCATION}/bin/mayapy.exe")
    set(Python3_EXECUTABLE "${MAYA_LOCATION}/bin/mayapy.exe")
  endif()
  if(NOT DEFINED Python3_INCLUDE_DIR AND EXISTS "${MAYA_LOCATION}/include/Python313/Python")
    set(Python3_INCLUDE_DIR "${MAYA_LOCATION}/include/Python313/Python")
  endif()
  if(NOT DEFINED Python3_LIBRARY AND EXISTS "${MAYA_LOCATION}/lib/python313.lib")
    set(Python3_LIBRARY "${MAYA_LOCATION}/lib/python313.lib")
  endif()

  find_package(pxr CONFIG REQUIRED PATHS "${MAYA_USD_ROOT}" NO_DEFAULT_PATH)

  if(pxr_FOUND)
    message(STATUS "Found MayaUSD: ${PXR_CMAKE_DIR} (USD ${PXR_MAJOR_VERSION}.${PXR_MINOR_VERSION}.${PXR_PATCH_VERSION})")
    set(USD_FOUND ON)
    set(MAYA_FOUND ON)
    set(_maya_usd_lib_dir "${MAYA_USD_ROOT}/lib")
    set(_maya_usd_inc_dir "${MAYA_USD_ROOT}/include")

    # USD & Hydra
    set(USD_INCLUDE_DIR "${_maya_usd_inc_dir}")
    set(USD_INCLUDE_DIRS "${_maya_usd_inc_dir}")
    set(USD_LIBRARIES hd hdsi hgi hgiGL usd usdImaging usdGeom usdLux hdMtlx usdMtlx)

    # Python (shared with Maya host)
    set(PYTHON_INCLUDE_DIR "${Python3_INCLUDE_DIRS}")
    set(PYTHON_INCLUDE_DIRS "${Python3_INCLUDE_DIRS}")
    set(PYTHON_LIBRARIES "${Python3_LIBRARIES}")
    set(USD_OVERRIDE_PYTHON ON)

    # TBB (shared with MayaUSD's tbb12.dll)
    find_library(_tbb_library_maya NAMES tbb12 tbb PATHS "${_maya_usd_lib_dir}" NO_DEFAULT_PATH)
    if(_tbb_library_maya)
      set(TBB_INCLUDE_DIRS "${_maya_usd_inc_dir}")
      set(TBB_LIBRARIES "${_tbb_library_maya}")
      set(USD_OVERRIDE_TBB ON)
    endif()
    unset(_tbb_library_maya CACHE)

    # OpenSubdiv
    find_library(_osd_cpu_maya NAMES osdCPU PATHS "${_maya_usd_lib_dir}" NO_DEFAULT_PATH)
    find_library(_osd_gpu_maya NAMES osdGPU PATHS "${_maya_usd_lib_dir}" NO_DEFAULT_PATH)
    if(_osd_cpu_maya AND _osd_gpu_maya)
      set(OPENSUBDIV_INCLUDE_DIRS "${_maya_usd_inc_dir}")
      set(OPENSUBDIV_LIBRARIES "${_osd_cpu_maya}" "${_osd_gpu_maya}")
      set(USD_OVERRIDE_OPENSUBDIV ON)
    endif()
    unset(_osd_cpu_maya CACHE)
    unset(_osd_gpu_maya CACHE)

    # OpenEXR (uses Imath already loaded by pxrConfig.cmake)
    find_package(OpenEXR CONFIG REQUIRED PATHS "${_maya_usd_lib_dir}/cmake/OpenEXR" NO_DEFAULT_PATH)
    if(TARGET OpenEXR::OpenEXR)
      set(USD_OVERRIDE_OPENEXR ON)
    endif()

    # OpenImageIO (shared with MayaUSD)
    find_package(OpenImageIO CONFIG REQUIRED PATHS "${_maya_usd_lib_dir}/cmake/OpenImageIO" NO_DEFAULT_PATH)
    if(TARGET OpenImageIO::OpenImageIO)
      set(USD_OVERRIDE_OPENIMAGEIO ON)
      # OIIO 2.5 farmhash.h checks __cpp_lib_bit_cast in C++20 without #include <bit>.
      set_property(TARGET OpenImageIO::OpenImageIO APPEND PROPERTY
        INTERFACE_COMPILE_OPTIONS $<$<COMPILE_LANGUAGE:CXX>:/FIbit>
      )
    endif()

    # Alembic (shared with MayaUSD)
    if(EXISTS "${_maya_usd_lib_dir}/Alembic.lib")
      set(ALEMBIC_ROOT_DIR "${MAYA_USD_ROOT}")
    endif()

    # MaterialX (already found via pxrConfig.cmake as MaterialX*MayaUSD)
    set(USD_OVERRIDE_MATERIALX ON)

    # Disable OSL initially when targeting MayaUSD (can be enabled later when OSL libs are added)
    message(STATUS "MayaUSD build: disabling WITH_CYCLES_OSL for initial Hydra delegate build")
    set(WITH_CYCLES_OSL OFF)

    unset(_maya_usd_lib_dir)
    unset(_maya_usd_inc_dir)
  else()
    message(FATAL_ERROR "Did not find pxrConfig.cmake in MAYA_USD_ROOT=${MAYA_USD_ROOT}")
  endif()
endif()
