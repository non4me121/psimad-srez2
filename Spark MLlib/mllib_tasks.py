"""Самостоятельная работа: Spark MLlib (5 заданий)."""
import sys

from pyspark.ml import Pipeline
from pyspark.ml.classification import GBTClassifier, LogisticRegression, RandomForestClassifier
from pyspark.ml.evaluation import BinaryClassificationEvaluator, RegressionEvaluator
from pyspark.ml.feature import StandardScaler, StringIndexer, VectorAssembler
from pyspark.ml.regression import LinearRegression
from pyspark.ml.tuning import CrossValidator, ParamGridBuilder
from pyspark.sql import SparkSession

sys.stdout.reconfigure(encoding="utf-8")

# Фиксированное число ядер: разбиение randomSplit зависит от числа партиций
spark = SparkSession.builder.appName("SparkMLlib").master("local[2]").getOrCreate()
spark.sparkContext.setLogLevel("ERROR")


def split(df):
    """Делит данные 70/30 и показывает, что попало в каждую выборку."""
    train_df, test_df = df.randomSplit([0.7, 0.3], seed=42)
    key = df.columns[0]
    print("train:", sorted(r[0] for r in train_df.select(key).collect()))
    print("test: ", sorted(r[0] for r in test_df.select(key).collect()))
    return train_df, test_df


def task1():
    print("\n=== Задание 1: векторизация и масштабирование признаков ===")
    data = [
        (1, "Toyota", 2015, 12000, 1.6),
        (2, "Ford", 2018, 45000, 2.0),
        (3, "Toyota", 2020, 80000, 2.5),
        (4, "Nissan", 2012, 8000, 1.5),
        (5, "Ford", 2019, 50000, 2.0),
        (6, "BMW", 2021, 150000, 3.0),
        (7, "Nissan", 2016, 20000, 1.6),
    ]
    df = spark.createDataFrame(data, ["id", "brand", "year", "price", "engine_vol"])

    df = StringIndexer(inputCol="brand", outputCol="brand_idx").fit(df).transform(df)
    df = VectorAssembler(
        inputCols=["brand_idx", "year", "engine_vol"], outputCol="raw_features"
    ).transform(df)
    df.select("id", "brand", "brand_idx", "raw_features").show(truncate=False)

    scaler = StandardScaler(
        inputCol="raw_features", outputCol="scaled_features", withStd=True, withMean=True
    )
    df = scaler.fit(df).transform(df)
    df.select("id", "price", "scaled_features").show(truncate=False)


def task2():
    print("\n=== Задание 2: линейная регрессия ===")
    data = [
        (1, 2010, 150000, 1.6, 5000),
        (2, 2015, 80000, 2.0, 12000),
        (3, 2018, 40000, 1.5, 18000),
        (4, 2020, 15000, 2.5, 30000),
        (5, 2012, 120000, 1.6, 7500),
        (6, 2022, 5000, 3.0, 50000),
        (7, 2016, 60000, 2.0, 15000),
        (8, 2019, 30000, 2.5, 25000),
    ]
    df = spark.createDataFrame(data, ["id", "year", "mileage", "engine_vol", "price"])
    train_df, test_df = split(df)

    assembler = VectorAssembler(
        inputCols=["year", "mileage", "engine_vol"], outputCol="features"
    )
    train_df, test_df = assembler.transform(train_df), assembler.transform(test_df)

    model = LinearRegression(featuresCol="features", labelCol="price").fit(train_df)
    print("coefficients (year, mileage, engine_vol):", model.coefficients)
    print("intercept:", model.intercept)

    predictions = model.transform(test_df)
    predictions.select("id", "price", "prediction").show()
    r2 = RegressionEvaluator(labelCol="price", metricName="r2").evaluate(predictions)
    print("R2 (test):", round(r2, 4))
    print("R2 (train):", round(model.summary.r2, 4))


def task3():
    print("\n=== Задание 3: одобрение кредита ===")
    data = [
        (1, 50000, 700, "Employed", 1),
        (2, 20000, 600, "Unemployed", 0),
        (3, 80000, 750, "Employed", 1),
        (4, 30000, 620, "Employed", 0),
        (5, 120000, 800, "Employed", 1),
        (6, 15000, 550, "Unemployed", 0),
        (7, 45000, 680, "Employed", 1),
        (8, 25000, 590, "Unemployed", 0),
        (9, 60000, 720, "Employed", 1),
        (10, 35000, 640, "Employed", 0),
    ]
    df = spark.createDataFrame(
        data, ["client_id", "income", "credit_score", "status", "approved"]
    )
    train_df, test_df = split(df)

    pipeline = Pipeline(stages=[
        StringIndexer(inputCol="status", outputCol="status_idx", handleInvalid="keep"),
        VectorAssembler(
            inputCols=["income", "credit_score", "status_idx"], outputCol="features"
        ),
        LogisticRegression(featuresCol="features", labelCol="approved", maxIter=10),
    ])
    predictions = pipeline.fit(train_df).transform(test_df)
    predictions.select("client_id", "approved", "probability", "prediction").show(truncate=False)
    auc = BinaryClassificationEvaluator(labelCol="approved").evaluate(predictions)
    print("ROC AUC:", round(auc, 4))


def task4():
    print("\n=== Задание 4: автопоиск лучших параметров ===")
    data = [
        (1, 7.4, 0.70, 0.0, 9.4, 0),
        (2, 7.8, 0.88, 0.0, 9.8, 0),
        (3, 7.8, 0.76, 0.04, 9.8, 1),
        (4, 11.2, 0.28, 0.56, 9.8, 1),
        (5, 7.4, 0.70, 0.0, 9.4, 0),
        (6, 7.4, 0.66, 0.0, 9.4, 0),
        (7, 7.9, 0.60, 0.06, 9.4, 1),
        (8, 7.3, 0.65, 0.0, 10.0, 1),
        (9, 7.8, 0.58, 0.02, 9.5, 1),
        (10, 7.5, 0.50, 0.36, 10.5, 1),
        (11, 6.7, 0.58, 0.08, 9.2, 0),
        (12, 7.5, 0.50, 0.36, 10.5, 1),
    ]
    features = ["acidity", "volatile_acidity", "citric_acid", "alcohol"]
    df = spark.createDataFrame(data, ["id", *features, "quality"])
    train_df, test_df = split(df)

    assembler = VectorAssembler(inputCols=features, outputCol="features")
    train_df, test_df = assembler.transform(train_df), assembler.transform(test_df)

    rf = RandomForestClassifier(featuresCol="features", labelCol="quality", seed=42)
    grid = (
        ParamGridBuilder()
        .addGrid(rf.maxDepth, [2, 4])
        .addGrid(rf.numTrees, [5, 10])
        .build()
    )
    evaluator = BinaryClassificationEvaluator(labelCol="quality", metricName="areaUnderROC")
    cv_model = CrossValidator(
        estimator=rf, estimatorParamMaps=grid, evaluator=evaluator, numFolds=2, seed=42
    ).fit(train_df)

    for params, metric in zip(grid, cv_model.avgMetrics):
        values = {p.name: v for p, v in params.items()}
        print(values, "-> средний ROC AUC:", round(metric, 4))
    best = cv_model.bestModel
    print("Лучшее numTrees:", best.getNumTrees)
    print("Лучшее maxDepth:", best.getOrDefault("maxDepth"))
    predictions = cv_model.transform(test_df)
    predictions.select("id", "quality", "probability", "prediction").show(truncate=False)
    print("ROC AUC (test):", round(evaluator.evaluate(predictions), 4))


def task5():
    print("\n=== Задание 5: отток абонентов ===")
    data = [
        (1, 45, "Month-to-month", 75.5, 1),
        (2, 60, "One year", 105.2, 0),
        (3, 22, "Month-to-month", 55.0, 1),
        (4, 30, "Two year", 20.5, 0),
        (5, 55, "One year", 90.0, 0),
        (6, 40, "Month-to-month", 85.5, 1),
        (7, 28, "Two year", 25.0, 0),
        (8, 65, "Month-to-month", 100.5, 1),
        (9, 50, "One year", 60.5, 0),
        (10, 35, "Two year", 30.0, 0),
        (11, 42, "Month-to-month", 80.0, 1),
        (12, 58, "One year", 95.0, 0),
        (13, 25, "Month-to-month", 50.0, 1),
        (14, 32, "Two year", 22.5, 0),
        (15, 52, "One year", 88.0, 0),
        (16, 38, "Month-to-month", 82.0, 1),
        (17, 29, "Two year", 26.0, 0),
        (18, 62, "Month-to-month", 98.0, 1),
        (19, 48, "One year", 65.0, 0),
        (20, 36, "Two year", 32.0, 0),
    ]
    df = spark.createDataFrame(
        data, ["client_id", "age", "contract_type", "monthly_charges", "churn"]
    )
    train_df, test_df = split(df)

    pipeline = Pipeline(stages=[
        StringIndexer(inputCol="contract_type", outputCol="contract_idx", handleInvalid="keep"),
        VectorAssembler(
            inputCols=["age", "contract_idx", "monthly_charges"], outputCol="features"
        ),
        GBTClassifier(featuresCol="features", labelCol="churn", maxIter=10, seed=42),
    ])
    predictions = pipeline.fit(train_df).transform(test_df)
    predictions.select("client_id", "churn", "probability", "prediction").show(truncate=False)
    auc = BinaryClassificationEvaluator(labelCol="churn").evaluate(predictions)
    print("ROC AUC:", round(auc, 4))


for task in (task1, task2, task3, task4, task5):
    task()
spark.stop()
