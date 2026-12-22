from setuptools import setup
setup(license='Apache-2.0',name='veknori',version='0.25.0b1',description='Typed postfix and infix language with structured program edits',
      packages=['veknori'],package_dir={'':'src'},package_data={'veknori':['*.h','service/*.h','vendor/*']},
      python_requires='>=3.9',entry_points={'console_scripts':['veknori=veknori.cli:entry']})
